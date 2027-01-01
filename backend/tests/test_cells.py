"""CSV cells as French spreadsheets write them: what is read, what is refused, and what the preview says."""
import csv
from datetime import date, time
import io
from pathlib import Path
from time import perf_counter

import pytest

from app.cells import CellError, load_weight, moment, number, read_clock, read_day, service_day, whole_number, working_hours
from app.imports import HEADERS, CellErrors, parse_row

ROOT = Path(__file__).resolve().parents[2]
DAY = date(2026, 9, 23)


def rows(kind):
    return list(csv.reader(io.StringIO((ROOT / f'examples/{kind}.csv').read_text(encoding='utf-8'))))


def refused(read, *args):
    with pytest.raises(CellError) as error:
        read(*args)
    return error.value.message


@pytest.mark.parametrize('text', ['2026-09-23', '23/09/2026', '23-09-2026', '23.09.2026', ' 23/9/2026 ', '23/09/2026 00:00',
                                  '2026-09-23T00:00:00', '23/09/2026 0:00', '23/09/2026   00:00:00',
                                  # As databases and programs export a date; read before French dates were.
                                  '2026-09-23 00:00:00.000', '2026-09-23T00:00:00.000Z', '2026-09-23T00:00:00Z',
                                  '2026-09-23T00:00:00+02:00', '2026-09-23 00:00:00+0000', '2026-09-23t00:00:00'])
def test_a_date_is_read_day_first_or_year_first(text):
    assert service_day('service_date', text) == DAY


@pytest.mark.parametrize('text', ['', '09/23/2026', '23/09/26', '31/02/2026', '23/09-2026', '2026/09/23', '46288', '23 sept. 2026',
                                  '23/09/2026 08:00', '2026-09-23T08:00:00Z', '2026-09-23T00:00:01', '01/01/0001', '٢٣/٠٩/٢٠٢٦'])
def test_any_other_date_is_refused_rather_than_guessed(text):
    assert refused(service_day, 'service_date', text).startswith('Enter a date such as 23/09/2026')


def test_a_date_that_could_be_month_first_is_always_day_first():
    assert read_day('05/01/2027') == date(2027, 1, 5)


@pytest.mark.parametrize('text,expected', [('08:30', time(8, 30)), ('8:30', time(8, 30)), ('08:30:00', time(8, 30)), ('8h30', time(8, 30)),
                                           ('08H30', time(8, 30)), ('8 h 30', time(8, 30)), ('8h', time(8)), ('0:00', time(0))])
def test_a_time_is_read_as_people_write_it(text, expected):
    assert read_clock(text) == expected


@pytest.mark.parametrize('text', ['', '8', '830', '24:00', '8:60', '8h5', '8:5', '0,354', '8:30 PM', '8h30min'])
def test_any_other_time_is_refused(text):
    assert read_clock(text) is None
    assert refused(moment, 'time_window_start', text, DAY).startswith('Enter a time such as 08:30')


@pytest.mark.parametrize('text', ['8h', '08:00', '23/09/2026 08:00', '2026-09-23T08:00', '2026-09-23 08:00:00', '2026-09-23T08:00:00+02:00'])
def test_a_window_time_is_a_moment_in_paris(text):
    assert moment('time_window_start', text, DAY) == '2026-09-23T08:00:00+02:00'


def test_a_complete_timestamp_is_checked_with_the_other_cells():
    assert moment('f', '2026-09-23T06:00:00Z', DAY) == '2026-09-23T06:00:00Z'  # Its offset is the model's to refuse.
    for text in ('2026-09-23 08:00:00 +0200', '2026-09-23T24:00:00+02:00', '2026-09-23T8:00:00+02:00', '2026-09-31T08:00:00+02:00', '2026-09-23T25:00:00+02:00'):
        assert refused(moment, 'f', text, DAY).startswith('Enter a date and time with its UTC offset')


def test_a_very_long_cell_is_refused_at_once():
    started = perf_counter()
    for filler in ' T0:':
        long = filler * 100_000
        for read, *rest in ((service_day,), (moment, DAY), (working_hours,), (whole_number, ','), (load_weight, ',')):
            for cell in (f'x{long}x', f'23/09/2026{long}x\nx', f'2026-09-23T{long}x'):
                refused(read, 'f', cell, *rest)
    # A few hundredths of a second; patterns that restart inside the filler took minutes.
    assert perf_counter() - started < 5


def test_the_paris_offset_follows_the_season_and_the_clock_changes():
    assert moment('f', '8h', date(2027, 1, 5)) == '2027-01-05T08:00:00+01:00'
    spring, autumn = date(2027, 3, 28), date(2026, 10, 25)
    assert moment('f', '1:30', spring).endswith('T01:30:00+01:00') and moment('f', '3h', spring).endswith('T03:00:00+02:00')
    assert refused(moment, 'f', '2h30', spring) == 'This local time does not exist in Europe/Paris.'
    assert 'happens twice' in refused(moment, 'f', '2h30', autumn)
    assert moment('f', '3h', autumn).endswith('T03:00:00+01:00')
    # The advice given for the repeated hour works.
    assert moment('f', '2026-10-25T02:30:00+01:00', autumn) == '2026-10-25T02:30:00+01:00'


@pytest.mark.parametrize('text', ['07:30-17:00', '7:30 - 17:00', '7h30-17h', '07h30 – 17h00', ' 07:30:00-17:00:00 '])
def test_working_hours(text):
    assert working_hours('monday', text) == {'start': '07:30', 'end': '17:00'}


@pytest.mark.parametrize('text', ['7-17', '07:30', '8h-12h-14h-18h', '8h-12h / 14h-18h', '07:30:15-17:00', '17-août', '07:30-'])
def test_other_working_hours_are_refused(text):
    assert refused(working_hours, 'monday', text).startswith('Write working hours as 07:30-17:00')
    assert working_hours('monday', ' ') is None


@pytest.mark.parametrize('text,expected', [
    ('1200', (1200, '')), (' 1200 ', (1200, '')), ('1 200', (1200, '')), ('1\u202f200', (1200, '')), ('1\u00a0234\u00a0567', (1234567, '')),
    ('120,5', (120, '5')), ('120.5', (120, '5')), ('1 200,50', (1200, '50')), ('120,00', (120, '00')), ('0,450', (0, '450')), ('1200,500', (1200, '500'))])
@pytest.mark.parametrize('mark', [',', '.'])
def test_numbers_with_spaces_and_either_decimal_mark(text, expected, mark):
    assert number('weight_kg', text, mark) == expected


def test_three_decimals_are_read_only_with_the_mark_of_the_file():
    assert number('weight_kg', '1,200', ',') == (1, '200') and number('weight_kg', '1.200', '.') == (1, '200')
    for text, mark in (('1,200', '.'), ('1.200', ','), ('12.000', ',')):
        # Only a delivery's weight may have decimals, so only there does the advice speak of them.
        assert refused(load_weight, 'weight_kg', text, mark).endswith('and decimals with at most two digits, like 1.25.')
        assert refused(whole_number, 'height_mm', text, mark).endswith('Write it without the separator, like 1200.')


@pytest.mark.parametrize('text', ['', '-5', '+5', '1 20', '1,2,3', '1.200,5', '1,200,000', '12kg', '1e3', ',5', '5,', 'NaN', '٥'])
def test_anything_else_is_not_a_number(text):
    assert number('weight_kg', text, ',') is None
    assert refused(whole_number, 'weight_kg', text, ',') == 'Use a nonnegative whole number in the stated unit.'
    # A delivery's weight may have decimals, so it is not asked for a whole number.
    assert refused(load_weight, 'weight_kg', text, ',') == 'Enter a weight in kilograms without the unit, such as 120 or 120.5.'


def test_a_load_is_rounded_up_to_the_kilogram():
    assert load_weight('weight_kg', '120,5', ',') == (121, True)
    assert load_weight('weight_kg', '120,01', ',') == (121, True)
    assert load_weight('weight_kg', '120,0', ',') == load_weight('weight_kg', '120,000', ',') == (120, False)
    assert load_weight('weight_kg', '0,2', ',') == (1, True)
    # Calculated by a spreadsheet or a program.
    assert load_weight('weight_kg', '12,3333333', ',') == (13, True)
    assert load_weight('weight_kg', '120.30000000000001', '.') == (121, True)


@pytest.mark.parametrize('column,says', [('height_mm', 'millimetres'), ('volume_dm3', 'cubic decimetres'), ('per_km_minor', 'cents'),
                                         ('service_seconds', 'seconds'), ('max_distance_m', 'metres'), ('gross_weight_kg', 'kilograms')])
def test_a_decimal_in_another_unit_is_refused_with_the_unit(column, says):
    # 3,6 in a column of millimetres is metres: rounding it to 4 mm would be a very small truck.
    for text in ('3,6', '3,0', '80,00', '4,000'):
        assert says in refused(whole_number, column, text, ',')
    assert whole_number(column, '3 600', ',') == 3600


@pytest.mark.parametrize('column', ['pallet_eur_units', 'priority', 'axle_count', 'max_stops'])
def test_a_count_has_no_other_unit_to_be_confused_with(column):
    assert whole_number(column, '4,00', ',') == 4
    assert refused(whole_number, column, '4,5', ',') == 'Enter a whole number.'


def test_every_unreadable_cell_of_a_row_is_named_at_once():
    row = dict(zip(HEADERS['orders'], rows('orders')[1]))
    row.update(service_date='09/23/2026', time_window_start='8 heures', active='oui', volume_dm3='1,2', latitude='nord')
    with pytest.raises(CellErrors) as error:
        parse_row('orders', row, ',')
    assert [e.field for e in error.value.errors] == ['active', 'location', 'service_date', 'time_window_start', 'volume_dm3']


def test_a_french_row_gives_the_same_record_as_the_standard_one():
    headers, standard, *_ = rows('orders')
    row = dict(zip(headers, standard))
    french = {**row, 'service_date': '23/09/2026', 'time_window_start': '8h', 'time_window_end': row['time_window_end'][11:16],
              'weight_kg': f"{int(row['weight_kg']) - 1},2", 'pallet_eur_units': f"{row['pallet_eur_units']},00"}
    assert row['service_date'] == '2026-09-23' and row['time_window_start'] == '2026-09-23T08:00:00+02:00'
    (record, written), (expected, nothing) = parse_row('orders', french, ','), parse_row('orders', row)
    assert record == expected and written == french['weight_kg'] and nothing is None


def test_a_french_vehicle_row_is_read_but_its_weights_stay_whole():
    headers, standard, *_ = rows('vehicles')
    row = dict(zip(headers, standard))
    french = {**row, 'monday': '7h30-17h', 'gross_weight_kg': '19 000', 'axle_load_kg': '11\u202f500'}
    vehicle, _ = parse_row('vehicles', french, ',')
    assert (vehicle.routing.gross_weight_kg, vehicle.routing.axle_load_kg) == (19000, 11500)
    assert vehicle.hours.monday.model_dump() == {'start': '07:30', 'end': '17:00'}
    # 7,5 in a truck's weight is tonnes, not a truck of 8 kg.
    with pytest.raises(CellErrors) as error:
        parse_row('vehicles', {**french, 'weight_kg': '7,5'}, ',')
    assert [(e.field, e.message) for e in error.value.errors] == [('weight_kg', 'This column is in whole kilograms: 3.5 t is 3500.')]
