"""One CSV cell at a time, as people and French spreadsheets write dates, times and numbers.

What a cell can only mean one way is read; anything else is refused with what to write instead, because
a load, a day or an hour read wrongly would go unnoticed into a plan."""
from datetime import date, datetime, time, timezone
import re

from pydantic import TypeAdapter, ValidationError

from app.messages import DATETIME
from app.planning import PARIS

# Spreadsheet programs write their own words for yes and no: TRUE/FALSE, or VRAI/FAUX in French.
BOOLEANS = {'true': True, 'false': False, 'vrai': True, 'faux': False}
# Day first, as in France, or ISO; spreadsheets and databases may add the midnight of a date kept with its
# time, with its fraction and offset. At most three spaces, so that a long cell is refused at once.
DAY_FIRST = re.compile(r'([0-9]{1,2})([/.-])([0-9]{1,2})\2([0-9]{4})')
ISO_DAY = re.compile(r'([0-9]{4})-([0-9]{2})-([0-9]{2})')
MIDNIGHT = re.compile(r'(?:[T_]|\s{1,3})0{1,2}:00(?::00(?:[.,]0+)?)?(?:Z|[+-][0-9]{2}:?[0-9]{2})?$', re.I)
CLOCK = re.compile(r'([0-9]{1,2})(?::([0-9]{2})(?::([0-9]{2}))?|\s?[hH](?:\s?([0-9]{2}))?)')
# A complete timestamp with its offset; the model checks that offset against Paris.
STAMP = re.compile(r'[0-9]{4}-[0-9]{2}-[0-9]{2}[Tt _].*([Zz]|[+-][0-9]{2}:?[0-9]{2})')
# Thousands may be set apart by a space (ordinary, non-breaking or narrow), never by a comma or a point.
NUMBER = re.compile(r'([0-9]{1,18}|[0-9]{1,3}(?:[ \u00a0\u2009\u202f][0-9]{3}){1,5})(?:([.,])([0-9]{1,18}))?')
TWO_WAYS_MESSAGE = 'This number can be read two ways, as thousands or as decimals. Write it without the separator, like 1200.'
TWO_WAYS_WEIGHT_MESSAGE = 'This number can be read two ways, as thousands or as decimals. Write thousands without the separator, like 1200, and decimals with at most two digits, like 1.25.'
INSTANT = TypeAdapter(datetime)  # As the time window itself is read.


class CellError(ValueError):
    def __init__(self, field, message):
        self.field, self.message = field, message


def yes_or_no(field: str, cell: str) -> bool:
    if (value := BOOLEANS.get(cell.strip().casefold())) is None:
        raise CellError(field, 'Use true or false.')
    return value


def coordinate(cell: str) -> float:
    """A number with a decimal point, or the decimal comma spreadsheets write in French."""
    cell = cell.strip()
    return float(cell.replace(',', '.') if cell.count(',') == 1 and '.' not in cell else cell)


def read_day(text: str) -> date | None:
    text = text.strip()
    if m := DAY_FIRST.fullmatch(text):
        year, month, day = int(m.group(4)), int(m.group(3)), int(m.group(1))
    elif m := ISO_DAY.fullmatch(text):
        year, month, day = map(int, m.groups())
    else:
        return None
    try:
        return date(year, month, day) if year >= 1900 else None
    except ValueError:
        return None


def read_clock(text: str) -> time | None:
    """A time of day: 08:30, 8:30, 8h30 or 8h."""
    if not (m := CLOCK.fullmatch(text.strip())):
        return None
    try:
        return time(int(m.group(1)), int(m.group(2) or m.group(4) or 0), int(m.group(3) or 0))
    except ValueError:
        return None


def service_day(field: str, cell: str) -> date:
    if (day := read_day(MIDNIGHT.sub('', cell.strip()))) is None:
        raise CellError(field, 'Enter a date such as 23/09/2026 or 2026-09-23, the day first or the year first.')
    return day


def moment(field: str, cell: str, day: date) -> str:
    """An instant in Paris as a complete timestamp. A time alone is on the row's own service day."""
    text = cell.strip()
    if STAMP.fullmatch(text):
        try:
            INSTANT.validate_python(text)
        except ValidationError:
            raise CellError(field, DATETIME) from None
        return text
    at = read_clock(text)
    if at is None and (m := re.fullmatch(r'([0-9/.-]{8,10})(?:T|\s)(.+)', text)):
        given, at = read_day(m.group(1)), read_clock(m.group(2))
        day, at = given or day, at if given else None
    if at is None:
        raise CellError(field, 'Enter a time such as 08:30 or 8h30, or a date and a time such as 23/09/2026 08:30.')
    wall, found = datetime.combine(day, at), {}
    for fold in (0, 1):
        # Through UTC: a wall time the clocks skip comes back as another one.
        real = wall.replace(tzinfo=PARIS, fold=fold).astimezone(timezone.utc).astimezone(PARIS)
        if real.replace(tzinfo=None) == wall:
            found[real.utcoffset()] = real.isoformat()
    if not found:
        raise CellError(field, 'This local time does not exist in Europe/Paris.')
    if len(found) > 1:
        raise CellError(field, 'The clocks change that night, so this time happens twice. Write it with its UTC offset, for example 2026-10-25T02:30:00+01:00.')
    return next(iter(found.values()))


def working_hours(field: str, cell: str) -> dict[str, str] | None:
    """A day's working hours, such as 07:30-17:00 or 7h30 - 17h; an empty cell is a day off."""
    if not cell.strip():
        return None
    times = [read_clock(part) for part in re.split('[-\u2013\u2014]', cell)]
    if len(times) != 2 or any(at is None or at.second for at in times):
        raise CellError(field, 'Write working hours as 07:30-17:00, or leave the cell empty for a day off.')
    return {'start': times[0].strftime('%H:%M'), 'end': times[1].strftime('%H:%M')}


def number(field: str, cell: str, mark: str, two_ways: str = TWO_WAYS_MESSAGE) -> tuple[int, str] | None:
    """The whole part and the decimals, as written, of a number that is not negative; None for anything
    else. `mark` is the file's own decimal mark: a comma when semicolons separate its columns, a point when
    commas do. With the other mark, 1.200 could be a thousand or a decimal: `two_ways` says what to write."""
    if not (m := NUMBER.fullmatch(cell.strip())):
        return None
    whole, used, decimals = m.groups()
    if used and used != mark and len(decimals) == 3 and re.fullmatch('[1-9][0-9]{0,2}', whole):
        raise CellError(field, two_ways)
    return int(re.sub(r'\D', '', whole)), decimals or ''


def whole_number(field: str, cell: str, mark: str) -> int:
    """A number of whole units. Decimals there usually mean a larger unit, such as metres in a column of
    millimetres, so they are refused rather than rounded, and so is 3,00, which would become 3 mm."""
    if (read := number(field, cell, mark)) is None:
        raise CellError(field, 'Use a nonnegative whole number in the stated unit.')
    value, decimals = read
    if not decimals:
        return value
    if field.endswith('_kg'):
        raise CellError(field, 'This column is in whole kilograms: 3.5 t is 3500.')
    if field.endswith('_mm'):
        raise CellError(field, 'This column is in whole millimetres: 3.6 m is 3600.')
    if field.endswith('_dm3'):
        raise CellError(field, 'This column is in whole cubic decimetres: 1.2 m³ is 1200.')
    if field.endswith('_minor'):
        raise CellError(field, 'This column is in whole cents: 0.85 € is 85.')
    if field.endswith('_seconds'):
        raise CellError(field, 'This column is in whole seconds: 5 minutes are 300.')
    if field.endswith('_m'):
        raise CellError(field, 'This column is in whole metres: 250 km are 250000.')
    if not decimals.strip('0'):
        return value  # A count, such as pallets or priority: 4,0 can only be 4.
    raise CellError(field, 'Enter a whole number.')


def load_weight(field: str, cell: str, mark: str) -> tuple[int, bool]:
    """A delivery's weight in whole kilograms, and whether its decimals were rounded up: a load is never understated."""
    if (read := number(field, cell, mark, TWO_WAYS_WEIGHT_MESSAGE)) is None:
        raise CellError(field, 'Enter a weight in kilograms without the unit, such as 120 or 120.5.')
    value, rounded = read[0], bool(read[1].strip('0'))
    return value + rounded, rounded
