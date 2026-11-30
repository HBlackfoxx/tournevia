"""Session and installation account endpoints; credentials never enter responses."""
import logging
from uuid import UUID

from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.accounts import LoginSession, User
from app.auth import (LoginRequest, NewUser, PasswordChange, PasswordReset, SessionRecord, UserChange, UserRecord, Identity,
                      Preferences, update_preferences, confirmed_user, cookie_name, device_cookie_name, set_device_cookie,
                      set_session_cookie, create_user, current_session, digest, finish_password_change, hash_password,
                      login_client, own_credentials, public_user, record_login, require_admin, require_current_admin,
                      reset_password, sign_in_slot, stored_credentials, update_user, verify_password, who)
from app.data_api import SourceProblem
from app.records import DataError, lock_owner

logger = logging.getLogger('app.auth')  # Account events share one logger name.


def auth_router() -> APIRouter:
    api = APIRouter(prefix='/api/v1', responses={n: {'model': SourceProblem} for n in (401,403,404,409,429)})

    def named_mode(request: Request):
        if request.app.state.settings.app_mode == 'local_demo':
            raise DataError(409, 'DEMO_MODE', 'Named accounts are unavailable in legacy unauthenticated demo mode.')

    @api.post('/session', response_model=SessionRecord, operation_id='login', responses={503: {'model': SourceProblem}})
    def sign_in(data: LoginRequest, request: Request, response: Response):
        """Sign in. Answers 503 `SIGN_IN_BUSY` while too many sign-ins are in progress."""
        named_mode(request)
        settings = request.app.state.settings
        client, device = login_client(request), request.cookies.get(device_cookie_name(settings))
        with sign_in_slot():
            # Hash outside any transaction, so slow Argon2 work holds neither a pooled connection nor the sign-in lock.
            with Session(request.app.state.engine) as session, session.begin():
                stored, keys = stored_credentials(session, data, client, device)
            matched = verify_password(stored, data.password)
            with Session(request.app.state.engine) as session, session.begin():
                result = record_login(session, data, keys, matched, request.cookies.get(cookie_name(settings)), device)
        if result is None:
            raise DataError(401, 'LOGIN_FAILED', 'Username or password is incorrect.')
        token, device, record = result
        set_session_cookie(response, settings, token, device)
        return record

    @api.get('/session', response_model=SessionRecord, operation_id='getSession')
    def read_session(record: SessionRecord = Depends(current_session)):
        return record

    @api.put('/preferences', response_model=Identity, operation_id='updatePreferences', dependencies=[Depends(current_session)])
    def preferences(data: Preferences, request: Request):
        named_mode(request)
        with Session(request.app.state.engine) as session, session.begin():
            return update_preferences(session, who(request), data)

    @api.put('/session/password', response_model=dict[str, bool], operation_id='changePassword',
             dependencies=[Depends(current_session)], responses={422: {'model': SourceProblem}})
    def change_password(data: PasswordChange, request: Request, response: Response):
        """Change the signed-in user's password; other sessions of this user end."""
        named_mode(request)
        if data.new_password.get_secret_value() == data.current_password.get_secret_value():
            raise DataError(422, 'PASSWORD_UNCHANGED', 'Choose a new password different from the current one.')
        token = request.cookies.get(cookie_name(request.app.state.settings), '')
        with Session(request.app.state.engine) as session, session.begin():
            stored, keys = own_credentials(session, who(request))
        matched = verify_password(stored, data.current_password)
        new_hash = hash_password(data.new_password) if matched else ''
        with Session(request.app.state.engine) as session, session.begin():
            device = finish_password_change(session, who(request), keys, matched, new_hash, token)
        if device is None:
            raise DataError(403, 'PASSWORD_INCORRECT', 'Your current password is incorrect.')
        set_device_cookie(response, request.app.state.settings, device)  # The old mark ended with the old password.
        return {'password_changed': True}

    @api.delete('/session', response_model=dict[str, bool], operation_id='logout', dependencies=[Depends(current_session)])
    def logout(request: Request, response: Response):
        named_mode(request)
        with Session(request.app.state.engine) as session, session.begin():
            session.execute(delete(LoginSession).where(LoginSession.token_hash == digest(request.cookies.get(cookie_name(request.app.state.settings), ''))))
        logger.info('sign_out user_id=%s', who(request).actor)
        response.delete_cookie(cookie_name(request.app.state.settings), path='/', secure=request.app.state.settings.app_mode != 'local', httponly=True, samesite='strict')
        return {'signed_out': True}

    def administrator(request: Request):
        named_mode(request); require_admin(who(request))

    admin_dependencies = [Depends(current_session), Depends(administrator)]

    def confirm_password(request: Request, password) -> None:
        """Changing who can sign in needs the administrator's password again: an unlocked
        browser or a stolen session alone cannot create an account or take one over."""
        with Session(request.app.state.engine) as session, session.begin():
            stored, keys = own_credentials(session, who(request))
        matched = verify_password(stored, password)
        with Session(request.app.state.engine) as session, session.begin():
            confirmed = confirmed_user(session, who(request), keys, matched) is not None
        if not confirmed:  # The failure count is committed first.
            raise DataError(403, 'PASSWORD_INCORRECT', 'Your current password is incorrect.')

    @api.get('/users', response_model=list[UserRecord], operation_id='listUsers', dependencies=admin_dependencies)
    def users(request: Request):
        with Session(request.app.state.engine) as session:
            return [public_user(u) for u in session.scalars(select(User).where(User.organization_id == who(request).organization_id).order_by(User.username))]

    @api.post('/users', response_model=UserRecord, status_code=201, operation_id='createUser', dependencies=admin_dependencies)
    def add_user(data: NewUser, request: Request):
        """Create an account in this company. Needs the acting administrator's `current_password`."""
        confirm_password(request, data.current_password)
        with Session(request.app.state.engine) as session, session.begin():
            lock_owner(session, who(request).organization_id)
            require_current_admin(session, who(request))
            return create_user(session, who(request).organization_id, data, by=who(request).actor)

    @api.post('/users/{key}/password', response_model=dict[str, bool], operation_id='resetUserPassword', dependencies=admin_dependencies)
    def reset_user_password(key: UUID, data: PasswordReset, request: Request):
        """Set a new password for another user of this company; their sessions end.
        Needs the acting administrator's `current_password`."""
        confirm_password(request, data.current_password)
        new_hash = hash_password(data.new_password)
        with Session(request.app.state.engine) as session, session.begin():
            reset_password(session, who(request), key, new_hash)
        return {'password_reset': True}

    @api.put('/users/{key}', response_model=UserRecord, operation_id='updateUser', dependencies=admin_dependencies)
    def change_user(key: UUID, data: UserChange, request: Request):
        """Change a user's name, role or active state; their sessions end.
        Needs the acting administrator's `current_password`."""
        confirm_password(request, data.current_password)
        with Session(request.app.state.engine) as session, session.begin():
            return update_user(session, who(request), key, data)

    return api
