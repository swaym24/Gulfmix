"""UAE calendar features for sales forecasting: weekends, paydays, public holidays, Ramadan and Eid.

Islamic dates use the Umm al-Qura calendar (hijridate). The UAE confirms Ramadan and Eid by moon sighting, so real dates
can differ by a day; that's close enough for weekly and yearly forecasts.
"""
from datetime import date, timedelta
from functools import lru_cache

from hijridate import Gregorian, Hijri


@lru_cache(maxsize=64)
def _islamic(year: int) -> dict:
    """Islamic periods that touch a Gregorian year, as sets of dates."""
    out = {"ramadan": set(), "eid_fitr": set(), "eid_adha": set(), "holiday": set(), "ramadan_day": {}}
    for hy in {Gregorian(year, 1, 1).to_hijri().year, Gregorian(year, 12, 31).to_hijri().year}:
        start = Hijri(hy, 9, 1).to_gregorian()
        end = Hijri(hy, 10, 1).to_gregorian()                    # Eid al-Fitr day 1
        d = date(start.year, start.month, start.day)
        i = 1
        while d < date(end.year, end.month, end.day):
            out["ramadan"].add(d); out["ramadan_day"][d] = i
            d += timedelta(days=1); i += 1
        fitr = date(end.year, end.month, end.day)
        for k in range(-1, 3):                                   # the last day of Ramadan to the 3rd day of Eid
            out["eid_fitr"].add(fitr + timedelta(days=k))
        arafah = Hijri(hy, 12, 9).to_gregorian()
        a = date(arafah.year, arafah.month, arafah.day)
        for k in range(0, 4):                                    # Arafat day + 3 days of Eid al-Adha
            out["eid_adha"].add(a + timedelta(days=k))
        for (m, dd) in ((1, 1), (3, 12)):                       # Hijri New Year, the Prophet's birthday
            g = Hijri(hy, m, dd).to_gregorian()
            out["holiday"].add(date(g.year, g.month, g.day))
    return out


def features(d: date) -> dict:
    isl = _islamic(d.year)
    fixed = d == date(d.year, 1, 1) or (d.month == 12 and d.day in (1, 2, 3))   # New Year, Commemoration and National Day
    month_end = (date(d.year + (d.month == 12), d.month % 12 + 1, 1) - d).days   # days until the 1st of next month
    return {
        "dow": d.weekday(), "weekend": int(d.weekday() in (5, 6)), "month": d.month, "dom": d.day,
        "payday": int(d.day >= 25 or d.day <= 3), "days_to_month_end": month_end,
        "ramadan": int(d in isl["ramadan"]), "ramadan_day": isl["ramadan_day"].get(d, 0),
        "eid": int(d in isl["eid_fitr"] or d in isl["eid_adha"]),
        "holiday": int(fixed or d in isl["holiday"] or d in isl["eid_fitr"] or d in isl["eid_adha"]),
        "national_day": int(d.month == 12 and d.day in (1, 2, 3)),
    }


LABELS = {
    "dow": "day of the week", "weekend": "weekends", "month": "time of year", "dom": "day of the month",
    "payday": "payday at month end", "days_to_month_end": "payday at month end", "ramadan": "Ramadan",
    "ramadan_day": "Ramadan", "eid": "Eid", "holiday": "public holidays", "national_day": "National Day",
    "season_sin": "time of year", "season_cos": "time of year", "season_sin2": "time of year", "season_cos2": "time of year",
    "last_year": "the same day last year", "complaints": "recent complaints", "branch_share": "branches",
}
