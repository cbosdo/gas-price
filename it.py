#!/usr/bin/python3

# SPDX-FileCopyrightText: 2026 Cédric Bosdonnat <cedric.bosdonnat@gmail.com>
#
# SPDX-License-Identifier: MIT

import csv
import io
import sys
from datetime import datetime
from itertools import groupby

import click

import writer
from fetch import open_or_download

BASE_URL = "https://www.mimit.gov.it/images/exportCSV"
SOURCE = "https://www.mimit.gov.it"

# Gas category -> (file name, KML title, color)
GAS_TYPES = {
    "diesel": ("diesel.kml", "Italy - Diesel", "yellow"),
    "diesel-premium": ("diesel-premium.kml", "Italy - Diesel Premium", "yellow"),
    "hvo": ("hvo.kml", "Italy - HVO", "yellow"),
    "sp95": ("sp95.kml", "Italy - SP95", "green"),
    "sp98": ("sp98.kml", "Italy - SP98 and premium", "green"),
    "gplc": ("gplc.kml", "Italy - GPLc", "blue"),
    "cng": ("cng.kml", "Italy - CNG", "blue"),
    "lng": ("lng.kml", "Italy - LNG", "blue"),
}

# Gas name in the prices file (lower case) -> category.
# The stations brands sell their own named variants of the same gas types.
GAS_NAMES = {
    "gasolio": "diesel",
    "gasolio artico": "diesel",
    "gasolio alpino": "diesel",
    "gasolio gelo": "diesel",
    "gasolio artico igloo": "diesel",
    "blue diesel": "diesel-premium",
    "blu diesel alpino": "diesel-premium",
    "supreme diesel": "diesel-premium",
    "hi-q diesel": "diesel-premium",
    "hiq perform+": "diesel-premium",
    "gasolio speciale": "diesel-premium",
    "gasolio premium": "diesel-premium",
    "diesel shell v power": "diesel-premium",
    "v-power diesel": "diesel-premium",
    "dieselmax": "diesel-premium",
    "excellium diesel": "diesel-premium",
    "s-diesel": "diesel-premium",
    "gasolio oro diesel": "diesel-premium",
    "gasolio energy d": "diesel-premium",
    "gasolio ecoplus": "diesel-premium",
    "gasolio plus": "diesel-premium",
    "gasolio prestazionale": "diesel-premium",
    "f101": "diesel-premium",
    "f-101": "diesel-premium",
    "e-diesel": "diesel-premium",
    "gp diesel": "diesel-premium",
    "benzina": "sp95",
    "blue super": "sp98",
    "benzina speciale": "sp98",
    "benzina speciale 98 ottani": "sp98",
    "benzina wr 100": "sp98",
    "benzina shell v power": "sp98",
    "benzina energy 98 ottani": "sp98",
    "benzina plus 98": "sp98",
    "benzina 100 ottani": "sp98",
    "benzina 102 ottani": "sp98",
    "hiq perform b100 ottani": "sp98",
    "verde speciale": "sp98",
    "gpl": "gplc",
    "metano": "cng",
    "l-gnc": "cng",
    "gnl": "lng",
}


def gas_category(name):
    name = name.strip().lower()
    if "hvo" in name:
        return "hvo"
    return GAS_NAMES.get(name)


def open_csv(binary_file):
    """
    Read a CSV file of the ministry: the first line is a comment about the
    extraction date, then comes the header and the '|' separated data.
    """
    text = io.TextIOWrapper(binary_file, encoding="utf-8", newline="")
    next(text)
    # Some names contain quotes or the separator: there is no quoting at all
    return csv.reader(text, delimiter="|", quoting=csv.QUOTE_NONE)


def read_stations(binary_file):
    """
    Get the coordinates of the stations: station ID -> (longitude, latitude).
    """
    rows = open_csv(binary_file)
    next(rows)  # header
    stations = {}
    for row in rows:
        try:
            # Some names contain the separator: only rely on the first and last fields
            stations[row[0]] = (float(row[-1]), float(row[-2]))
        except (ValueError, IndexError):
            # Station without known position
            continue
    return stations


def write_prices(binary_file, stations, writers):
    """
    Stream the prices into the writers. The file is sorted by station.
    """
    rows = open_csv(binary_file)
    next(rows)  # header
    unhandled = set()

    for station_id, station_rows in groupby(rows, key=lambda row: row[0]):
        position = stations.get(station_id)
        if position is None:
            continue

        # The stations have a different price for self and served: keep the cheapest
        best = {}
        for _, name, price, is_self, date in station_rows:
            category = gas_category(name)
            if category is None:
                if name not in unhandled:
                    unhandled.add(name)
                    print(f"Unhandled gas type: {name}", file=sys.stderr)
                continue
            value = float(price)
            if value <= 0:
                continue
            if category not in best or value < best[category][0]:
                best[category] = (value, price, is_self == "1", date)

        for category, (_, price, is_self, date) in best.items():
            update_time = datetime.strptime(date, "%d/%m/%Y %H:%M:%S").isoformat() + "Z"
            # There is no timetable in the data: the self service price is the
            # closest thing to a vending machine.
            writers[category].writeStation(
                price, update_time, position[0], position[1], is_self
            )


def process(stations_file, prices_file, out):
    stations = read_stations(stations_file)
    writers = writer.create_writers(out, SOURCE, GAS_TYPES)
    try:
        write_prices(prices_file, stations, writers)
    finally:
        for w in writers.values():
            w.close()


@click.command()
@click.option("-s", "stations_in", help="Stations CSV file to use instead of downloading")
@click.option("-p", "prices_in", help="Prices CSV file to use instead of downloading")
@click.option("-o", "out", help="Directory to write the KML files to", default=".")
def main(stations_in, prices_in, out):
    try:
        # The files are on disk: only the stations coordinates are kept in memory
        with open_or_download(
            stations_in, f"{BASE_URL}/anagrafica_impianti_attivi.csv"
        ) as stations_file, open_or_download(
            prices_in, f"{BASE_URL}/prezzo_alle_8.csv"
        ) as prices_file:
            process(stations_file, prices_file, out)
    except RuntimeError as e:
        print(e, file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
