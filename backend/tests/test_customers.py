"""Saved customers: one reviewed entrance reused by every later delivery, by hand or by import."""
import csv
import io

import pytest
from sqlalchemy.orm import Session

from app.config import ROOT
from app.geocoding import AddressCandidate
from app.imports import import_csv
from test_geocoding import WRITE, client_for
from test_numbering import DAY, delivery, upload

pytestmark = pytest.mark.postgres
ENTRANCE = {'latitude': 48.8156, 'longitude': 2.3889}


def customer(code='CLI-1', **changes):
    return {'code': code, 'name': 'Boulangerie Fictive', 'address': '5 Rue Fictive, 94200 Ivry-sur-Seine',
            'location': {**ENTRANCE, 'reviewed': False}, 'usual_hours': {'start': '06:00', 'end': '09:00'},
            'service_seconds': 600, 'required_skills': ['TAIL_LIFT'], 'instructions': 'Back door.', **changes}


def reviewed_customer(client, code='CLI-1', **changes):
    created = client.post('/api/v1/customers', json=customer(code, **changes), headers=WRITE)
    assert created.status_code == 201, created.text
    # As for any point: saved first, then confirmed in a version-checked edit.
    assert created.json()['data']['location']['reviewed'] is False
    confirmed = {**created.json()['data'], 'location': {**ENTRANCE, 'reviewed': True}}
    response = client.put(f"/api/v1/customers/{created.json()['id']}", json=confirmed, headers={**WRITE, 'If-Match': '"1"'})
    assert response.status_code == 200 and response.json()['data']['location']['reviewed'] is True
    return response.json()


def seed_orders(client):
    assert upload(client, (ROOT / 'examples/orders.csv').read_bytes(), dry=False).json()['committed']


def test_customers_are_listed_searched_and_counted(database):
    with client_for(database) as client:
        reviewed_customer(client)
        client.post('/api/v1/customers', json=customer('CLI-2', name='Garage Exemple', location=None), headers=WRITE)
        assert client.post('/api/v1/customers', json=customer('CLI-2'), headers=WRITE).json()['code'] == 'IDENTIFIER_CONFLICT'
        assert [c['data']['code'] for c in client.get('/api/v1/customers').json()] == ['CLI-1', 'CLI-2']
        assert [c['data']['code'] for c in client.get('/api/v1/customers', params={'q': 'garage'}).json()] == ['CLI-2']
        assert [c['data']['code'] for c in client.get('/api/v1/customers', params={'status': 'missing'}).json()] == ['CLI-2']
        assert client.get('/api/v1/customers/summary').json() == {'total': 2, 'active': 2, 'inactive': 0, 'review': 0, 'missing': 1}
        bad = client.post('/api/v1/customers', json=customer('CLI-3', usual_hours={'start': '10:00', 'end': '09:00'}), headers=WRITE)
        assert bad.status_code == 422


def test_a_delivery_for_a_customer_reuses_its_reviewed_entrance_and_only_that_point(database):
    with client_for(database) as client:
        seed_orders(client)
        reviewed_customer(client)
        linked = client.post('/api/v1/orders', json={**delivery(client, 'D-1'), 'customer': 'CLI-1', 'location': None}, headers=WRITE)
        assert linked.status_code == 201, linked.text
        assert linked.json()['data']['location'] == {**ENTRANCE, 'reviewed': True}
        # The very same point is the customer's reviewed entrance; another point is the delivery's own.
        same = client.post('/api/v1/orders', json={**delivery(client, 'D-2'), 'customer': 'CLI-1',
                                                   'location': {**ENTRANCE, 'reviewed': False}}, headers=WRITE)
        assert same.json()['data']['location']['reviewed'] is True
        other = client.post('/api/v1/orders', json={**delivery(client, 'D-3'), 'customer': 'CLI-1',
                                                    'location': {'latitude': 48.82, 'longitude': 2.39, 'reviewed': True}}, headers=WRITE)
        assert other.json()['data']['location']['reviewed'] is False
        # A review cannot be claimed without a customer.
        alone = client.post('/api/v1/orders', json={**delivery(client, 'D-4'), 'location': {**ENTRANCE, 'reviewed': True}}, headers=WRITE)
        assert alone.json()['data']['location']['reviewed'] is False
        unknown = client.post('/api/v1/orders', json={**delivery(client, 'D-5'), 'customer': 'NOPE'}, headers=WRITE)
        assert unknown.status_code == 422 and unknown.json()['code'] == 'CUSTOMER_UNKNOWN'


def test_a_reviewed_delivery_is_saved_as_a_customer_and_linked_to_it(database):
    with client_for(database) as client:
        seed_orders(client)
        order = client.get('/api/v1/orders', params={'service_date': '2026-09-23'}).json()[0]
        reviewed = {**order['data'], 'location': {**order['data']['location'], 'reviewed': True}}
        order = client.put(f"/api/v1/orders/{order['id']}", json=reviewed, headers={**WRITE, 'If-Match': f'"{order["version"]}"'}).json()
        path = f"/api/v1/orders/{order['id']}/customer"
        assert client.post(path, json={'code': 'CLI-9', 'name': 'Client'}, headers={**WRITE, 'If-Match': '"1"'}).status_code == 412
        saved = client.post(path, json={'code': 'CLI-9', 'name': 'Client'}, headers={**WRITE, 'If-Match': f'"{order["version"]}"'})
        assert saved.status_code == 201, saved.text
        made, linked = saved.json()['customer']['data'], saved.json()['order']['data']
        assert made['location'] == order['data']['location'] and made['location']['reviewed'] is True
        assert made['address'] == order['data']['address'] and made['usual_hours'] == {'start': '08:00', 'end': '11:30'}
        assert linked['customer'] == 'CLI-9' and linked['location']['reviewed'] is True
        again = client.post(path, json={'code': 'CLI-9', 'name': 'Client'},
                            headers={**WRITE, 'If-Match': f'"{saved.json()["order"]["version"]}"'})
        assert again.json()['code'] == 'IDENTIFIER_CONFLICT'


def file(*rows, columns=('priority', 'customer')):
    """Example delivery rows with (external_id, address, latitude, longitude, customer)."""
    header, template = list(csv.reader(io.StringIO((ROOT / 'examples/orders.csv').read_text(encoding='utf-8'))))[:2]
    out = io.StringIO()
    writer = csv.writer(out, lineterminator='\n')
    writer.writerow([*header, *columns])
    for external_id, address, latitude, longitude, code in rows:
        row = dict(zip(header, template), external_id=external_id, address=address, latitude=latitude, longitude=longitude,
                   service_date=DAY, time_window_start=f'{DAY}T08:00:00+01:00', time_window_end=f'{DAY}T17:00:00+01:00')
        writer.writerow([*(row[name] for name in header), *({'priority': '0', 'customer': code}[c] for c in columns)])
    return out.getvalue().encode()


def test_an_import_takes_the_entrance_of_the_customer_it_names_or_whose_address_it_repeats(database):
    with client_for(database) as client:
        reviewed_customer(client)
        content = file(('I-1', '', '', '', 'CLI-1'),                                   # by code, address from the customer
                       ('I-2', '5 rue fictive,  94200 IVRY-SUR-SEINE', '', '', ''),     # by the same address
                       ('I-3', 'Somewhere else', '48.90', '2.30', 'CLI-1'),            # its own point, far from the entrance
                       ('I-4', 'Elsewhere', '', '', ''))
        preview = upload(client, content).json()
        assert preview['errors'] == [], preview['errors']
        rows = {r['data']['external_id']: r for r in preview['rows']}
        assert (rows['I-1']['location_source'], rows['I-1']['customer_match']) == ('CUSTOMER', 'CODE')
        assert rows['I-1']['data']['address'] == '5 Rue Fictive, 94200 Ivry-sur-Seine'
        assert rows['I-1']['data']['location'] == {**ENTRANCE, 'reviewed': True}
        assert (rows['I-2']['location_source'], rows['I-2']['customer_match'], rows['I-2']['data']['customer']) == ('CUSTOMER', 'ADDRESS', 'CLI-1')
        assert rows['I-3']['location_source'] == 'FILE'
        assert 'CUSTOMER_POINT_DIFFERS' in [w['code'] for w in rows['I-3']['warnings']]
        assert rows['I-4']['location_source'] == 'NONE' and rows['I-4']['customer_match'] is None
        assert upload(client, content, dry=False).json()['committed']
        saved = {o['data']['external_id']: o['data'] for o in client.get('/api/v1/orders', params={'service_date': DAY}).json()}
        assert saved['I-1']['location']['reviewed'] is True and saved['I-2']['location']['reviewed'] is True
        assert saved['I-3']['location']['reviewed'] is False
        # Importing the same file again changes nothing, reviews included.
        again = upload(client, content).json()
        assert again['errors'] == [] and {r['action'] for r in again['rows']} == {'UNCHANGED'}
        unknown = upload(client, file(('I-9', 'X', '', '', 'NOPE'))).json()
        assert [(e['field'], e['message']) for e in unknown['errors']] == [('customer', 'No saved customer has this code.')]
        # Files that stop after priority, or before it, are still read.
        assert upload(client, file(('I-10', 'X', '', '', ''), columns=('priority',))).json()['errors'] == []
        assert upload(client, file(('I-11', 'X', '', '', ''), columns=())).json()['errors'] == []
        reordered = upload(client, file(('I-12', 'X', '', '', ''), columns=('customer', 'priority'))).json()
        assert reordered['errors'][0]['field'] == 'headers'


def test_a_customer_code_deliveries_name_cannot_change_and_an_old_rename_fails_only_its_row(database):
    from sqlalchemy import text
    engine, _, _ = database
    with client_for(database) as client:
        seed_orders(client)
        saved = reviewed_customer(client)
        linked = client.post('/api/v1/orders', json={**delivery(client, 'D-1'), 'customer': 'CLI-1', 'location': None}, headers=WRITE)
        assert linked.status_code == 201, linked.text
        at = {**WRITE, 'If-Match': f'"{saved["version"]}"'}
        renamed = client.put(f"/api/v1/customers/{saved['id']}", json={**saved['data'], 'code': 'CLI-9'}, headers=at)
        assert renamed.status_code == 409
        assert (renamed.json()['code'], renamed.json()['identifiers']) == ('CUSTOMER_IN_USE', ['D-1'])
        # Its other details still change, and a customer no delivery names may take a new code.
        assert client.put(f"/api/v1/customers/{saved['id']}", json={**saved['data'], 'name': 'Renamed'}, headers=at).status_code == 200
        unused = reviewed_customer(client, 'CLI-2')
        recoded = client.put(f"/api/v1/customers/{unused['id']}", json={**unused['data'], 'code': 'CLI-3'},
                             headers={**WRITE, 'If-Match': f'"{unused["version"]}"'})
        assert recoded.status_code == 200 and recoded.json()['data']['code'] == 'CLI-3'
        # A code changed before renames were refused: re-importing the delivery names its row instead of failing.
        with engine.begin() as connection:
            connection.execute(text("UPDATE customers SET identifier = 'CLI-OLD', data = jsonb_set(data, '{code}', '\"CLI-OLD\"') "
                                    "WHERE identifier = 'CLI-1'"))
        again = client.post('/api/v1/imports/orders?dry_run=true&update_existing=true', headers={**WRITE, 'Content-Type': 'text/csv'},
                            content=file(('D-1', '5 Rue Fictive, 94200 Ivry-sur-Seine', '48.8156', '2.3889', ''), columns=('priority',)))
        assert again.status_code == 422
        assert [(e['row'], e['field'], e['message']) for e in again.json()['errors']] == [(2, 'customer', 'No saved customer has this code.')]


def test_a_corrected_address_is_looked_up_although_the_row_repeats_the_customer(database):
    engine, _, settings = database
    with client_for(database) as client:
        seed_orders(client)
        reviewed_customer(client)
        client.post('/api/v1/orders', json={**delivery(client, 'D-1'), 'address': '5 Rue Fictive, 94200 Ivry-sur-Seine',
                                            'customer': 'CLI-1', 'location': None}, headers=WRITE)
    asked = []

    def locate(address):
        asked.append(address)
        return AddressCandidate(label=address, latitude=48.8014, longitude=2.1301, score=.95, kind='housenumber')

    locate.stopped = locate.weak = None

    def row(address):
        with Session(engine) as session:
            return import_csv(session, settings.demo_organization_id, 'orders', file(('D-1', address, '', '', 'CLI-1')), True,
                              locate=locate, update_existing=True).rows[0]

    found = row('1 Place Fictive, 78000 Versailles')
    assert asked == ['1 Place Fictive, 78000 Versailles'] and found.location_source == 'ADDRESS'
    assert (found.data.location.latitude, found.data.location.reviewed) == (48.8014, False)
    assert 'REVIEW_AGAIN' in [w.code for w in found.warnings]
    # The customer's own address, however it is written, needs no lookup.
    assert row('5 RUE FICTIVE 94200 Ivry sur Seine').data.location.reviewed and len(asked) == 1


def test_a_delivery_given_another_customer_or_address_takes_that_entrance_or_a_new_review(database):
    def put(row, **changes):
        response = client.put(f"/api/v1/orders/{row['id']}", json={**row['data'], **changes},
                              headers={**WRITE, 'If-Match': f'"{row["version"]}"'})
        assert response.status_code == 200, response.text
        return response.json()

    def again(*cells):
        done = client.post('/api/v1/imports/orders?dry_run=false&update_existing=true', headers={**WRITE, 'Content-Type': 'text/csv'},
                           content=file(cells))
        assert done.status_code == 200, done.text
        return done.json()['rows'][0]

    with client_for(database) as client:
        seed_orders(client)
        reviewed_customer(client)
        other = {'latitude': 48.8566, 'longitude': 2.3522}
        client.post('/api/v1/customers', json=customer('CLI-2', name='Garage Exemple', address='9 Rue Exemple, 75004 Paris',
                                                       location={**other, 'reviewed': False}), headers=WRITE)
        client.post('/api/v1/customers', json=customer('CLI-3', address='7 Rue Sans Point, 75011 Paris', location=None), headers=WRITE)
        address = '5 Rue Fictive, 94200 Ivry-sur-Seine'
        order = client.post('/api/v1/orders', json={**delivery(client, 'D-1'), 'address': address, 'customer': 'CLI-1', 'location': None},
                            headers=WRITE).json()
        assert order['data']['location'] == {**ENTRANCE, 'reviewed': True}
        # Another address at the customer's entrance is no longer that reviewed entrance.
        away = put(order, address='1 Place Fictive, Versailles')
        assert away['data']['location'] == {**ENTRANCE, 'reviewed': False}
        # Removing the point does not bring that entrance back as reviewed, now or in a later save.
        away = put(away, location=None)
        assert away['data']['location'] == {**ENTRANCE, 'reviewed': False}
        back = put(away, address=address, location=None)
        assert back['data']['location'] == {**ENTRANCE, 'reviewed': True}
        assert put(back, address='1 Place Fictive, Versailles', location=None)['data']['location'] == {**ENTRANCE, 'reviewed': False}
        put(client.get(f"/api/v1/orders/{order['id']}").json(), address=address, location=None)
        # By import: the entrance of the customer the row now names, with that entrance's own review.
        row = again('D-1', '9 Rue Exemple, 75004 Paris', '', '', 'CLI-2')
        assert (row['location_source'], row['data']['location']) == ('CUSTOMER', {**other, 'reviewed': False})
        assert 'REVIEW_AGAIN' in [w['code'] for w in row['warnings']]
        row = again('D-1', address, '', '', 'CLI-1')
        assert (row['location_source'], row['data']['location']) == ('CUSTOMER', {**ENTRANCE, 'reviewed': True})
        assert 'REVIEW_AGAIN' not in [w['code'] for w in row['warnings']]
        # A customer without an entrance: the old point stays, to be reviewed again.
        row = again('D-1', '7 Rue Sans Point, 75011 Paris', '', '', 'CLI-3')
        assert row['data']['location'] == {**ENTRANCE, 'reviewed': False}
        assert 'REVIEW_AGAIN' in [w['code'] for w in row['warnings']]
        # A new delivery naming a customer uses its entrance, and the preview says when the address is another one.
        row = again('D-9', '1 Place Fictive, Versailles', '', '', 'CLI-1')
        assert (row['location_source'], row['data']['location']) == ('CUSTOMER', {**ENTRANCE, 'reviewed': True})
        assert 'CUSTOMER_ADDRESS_DIFFERS' in [w['code'] for w in row['warnings']]
        # An address the customer is known by, without its code, gives its entrance again.
        row = again('D-1', address, '', '', '')
        assert (row['customer_match'], row['data']['location']) == ('ADDRESS', {**ENTRANCE, 'reviewed': True})
        saved = next(o for o in client.get('/api/v1/orders', params={'service_date': DAY}).json() if o['data']['external_id'] == 'D-1')
        assert saved['data']['location'] == {**ENTRANCE, 'reviewed': True} and saved['data']['customer'] == 'CLI-1'
        # A customer whose own address changes needs its entrance reviewed again.
        found = client.get('/api/v1/customers', params={'q': 'CLI-1'}).json()[0]
        changed = client.put(f"/api/v1/customers/{found['id']}", json={**found['data'], 'address': '1 Place Fictive, Versailles'},
                             headers={**WRITE, 'If-Match': f'"{found["version"]}"'})
        assert changed.json()['data']['location'] == {**ENTRANCE, 'reviewed': False}


def test_rows_without_a_number_can_name_a_customer(database):
    with client_for(database) as client:
        seed_orders(client)
        reviewed_customer(client)
        assert client.put('/api/v1/workspace/numbering', json={'format': 'L-{N:3}', 'start': 1}, headers=WRITE).status_code == 200
        done = upload(client, file(('', '', '', '', 'CLI-1'), ('', '1 Place Fictive, Versailles', '48.80', '2.13', '')), dry=False)
        assert done.status_code == 200, done.text
        assert [(r['data']['external_id'], r['location_source'], r['data']['location']['reviewed']) for r in done.json()['rows']] == [
            ('L-001', 'CUSTOMER', True), ('L-002', 'FILE', False)]


@pytest.mark.parametrize('point', [None, {'latitude': 48.86, 'longitude': 2.35, 'reviewed': False}])
def test_an_import_never_brings_the_entrance_back_as_reviewed_for_an_address_that_left_the_customer(database, point):
    with client_for(database) as client:
        seed_orders(client)
        # Saved while the customer had no entrance yet, or with a point of its own.
        client.post('/api/v1/customers', json=customer(location=None), headers=WRITE)
        saved = client.post('/api/v1/orders', json={**delivery(client, 'D-1'), 'address': '5 Rue Fictive, 94200 Ivry-sur-Seine',
                                                    'customer': 'CLI-1', 'location': point}, headers=WRITE)
        assert saved.status_code == 201, saved.text
        row = client.get('/api/v1/customers').json()[0]
        for version in (1, 2):
            assert client.put(f"/api/v1/customers/{row['id']}", json=customer(location={**ENTRANCE, 'reviewed': version == 2}),
                              headers={**WRITE, 'If-Match': f'"{version}"'}).status_code == 200
        cells = ('', '') if point is None else (str(ENTRANCE['latitude']), str(ENTRANCE['longitude']))
        done = client.post('/api/v1/imports/orders?dry_run=false&update_existing=true', headers={**WRITE, 'Content-Type': 'text/csv'},
                           content=file(('D-1', '1 Place Fictive, 78000 Versailles', *cells, 'CLI-1')))
        assert done.status_code == 200, done.text
        assert done.json()['rows'][0]['data']['location'] == {**ENTRANCE, 'reviewed': False}
        kept = client.get(f"/api/v1/orders/{saved.json()['id']}").json()['data']
        assert kept['location'] == {**ENTRANCE, 'reviewed': False}


def test_a_reviewed_delivery_keeps_its_review_when_it_first_names_a_customer_at_the_same_point(database):
    with client_for(database) as client:
        seed_orders(client)
        address = '5 Rue Fictive, 94200 Ivry-sur-Seine'
        order = client.post('/api/v1/orders', json={**delivery(client, 'D-1'), 'address': address,
                                                    'location': {**ENTRANCE, 'reviewed': False}}, headers=WRITE).json()
        order = client.put(f"/api/v1/orders/{order['id']}", json={**order['data'], 'location': {**ENTRANCE, 'reviewed': True}},
                           headers={**WRITE, 'If-Match': '"1"'}).json()
        assert order['data']['location']['reviewed']
        client.post('/api/v1/customers', json=customer(), headers=WRITE)  # The same entrance, which nobody has reviewed.
        done = client.post('/api/v1/imports/orders?dry_run=false&update_existing=true', headers={**WRITE, 'Content-Type': 'text/csv'},
                           content=file(('D-1', address, '', '', 'CLI-1'))).json()
        assert done['committed'] and done['rows'][0]['data']['location']['reviewed']  # What the preview says...
        order = client.get(f"/api/v1/orders/{order['id']}").json()
        assert order['data']['customer'] == 'CLI-1' and order['data']['location']['reviewed']  # ...is what is saved,
        order = client.put(f"/api/v1/orders/{order['id']}", json={**order['data'], 'instructions': 'Ring twice.'},
                           headers={**WRITE, 'If-Match': f'"{order["version"]}"'}).json()
        assert order['data']['location']['reviewed']  # also when it is saved again.


def test_a_delivery_at_an_entrance_to_review_can_be_confirmed_by_itself(database):
    with client_for(database) as client:
        seed_orders(client)
        row = reviewed_customer(client)
        moved = client.put(f"/api/v1/customers/{row['id']}", json={**row['data'], 'address': '1 Place Fictive, 78000 Versailles'},
                           headers={**WRITE, 'If-Match': f'"{row["version"]}"'}).json()
        assert moved['data']['location']['reviewed'] is False
        assert upload(client, file(('D-1', '', '', '', 'CLI-1')), dry=False).json()['committed']
        order = next(o for o in client.get('/api/v1/orders', params={'service_date': DAY}).json() if o['data']['external_id'] == 'D-1')
        assert order['data']['location'] == {**ENTRANCE, 'reviewed': False}
        confirmed = client.put(f"/api/v1/orders/{order['id']}", json={**order['data'], 'location': {**ENTRANCE, 'reviewed': True}},
                               headers={**WRITE, 'If-Match': f'"{order["version"]}"'}).json()
        assert confirmed['data']['location']['reviewed'] is True
        # The customer's entrance itself still waits for its review.
        assert client.get('/api/v1/customers').json()[0]['data']['location']['reviewed'] is False


def test_a_new_address_asks_for_a_review_even_at_the_entrance_of_the_customer_first_named(database):
    with client_for(database) as client:
        seed_orders(client)
        reviewed_customer(client)
        order = client.post('/api/v1/orders', json={**delivery(client, 'D-1'), 'address': '9 Rue Exemple, Paris',
                                                    'location': {**ENTRANCE, 'reviewed': False}}, headers=WRITE).json()
        order = client.put(f"/api/v1/orders/{order['id']}", json={**order['data'], 'location': {**ENTRANCE, 'reviewed': True}},
                           headers={**WRITE, 'If-Match': '"1"'}).json()
        assert order['data']['location']['reviewed'] is True
        done = client.post('/api/v1/imports/orders?dry_run=false&update_existing=true', headers={**WRITE, 'Content-Type': 'text/csv'},
                           content=file(('D-1', '1 Place Fictive, Versailles', str(ENTRANCE['latitude']), str(ENTRANCE['longitude']), 'CLI-1'))).json()
        row = done['rows'][0]
        assert 'REVIEW_AGAIN' in [w['code'] for w in row['warnings']] and row['data']['location']['reviewed'] is False
        assert client.get(f"/api/v1/orders/{order['id']}").json()['data']['location'] == {**ENTRANCE, 'reviewed': False}
