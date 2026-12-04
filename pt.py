#!/usr/bin/python3

# SPDX-FileCopyrightText: 2026 Cédric Bosdonnat <cedric.bosdonnat@gmail.com>
#
# SPDX-License-Identifier: MIT

import os.path
import sys
from concurrent.futures import ThreadPoolExecutor

import click

import writer
from fetch import get_json

BASE_URL = "https://precoscombustiveis.dgeg.gov.pt/api/PrecoComb"
SOURCE = "https://precoscombustiveis.dgeg.gov.pt"
PAGE_SIZE = 500
WORKERS = 8

# Gas type ID -> (file name, KML title, color)
GAS_TYPES = {
    2115: ("b15.kml", "Portugal - B15", "yellow"),
    2101: ("diesel.kml", "Portugal - Diesel", "yellow"),
    2105: ("diesel-premium.kml", "Portugal - Diesel Premium", "yellow"),
    3201: ("sp95.kml", "Portugal - SP95", "green"),
    3205: ("sp95-premium.kml", "Portugal - SP95 Premium", "green"),
    3400: ("sp98.kml", "Portugal - SP98", "green"),
    3405: ("sp98-premium.kml", "Portugal - SP98 Premium", "green"),
    1120: ("gplc.kml", "Portugal - GPLc", "blue"),
    1143: ("cng-kg.kml", "Portugal - CNG (€/kg)", "blue"),
    1141: ("cng-m3.kml", "Portugal - CNG (€/m3)", "blue"),
    1142: ("lng.kml", "Portugal - LNG", "blue"),
}


def create_writers(out_dir):
    os.makedirs(out_dir, exist_ok=True)
    return {
        gas_id: writer.KmlWriter(os.path.join(out_dir, filename), title, SOURCE, color)
        for gas_id, (filename, title, color) in GAS_TYPES.items()
    }


def get_result(path, params=None):
    data = get_json(f"{BASE_URL}/{path}", params=params)
    if not data.get("status"):
        raise RuntimeError(f"{path} failed: {data.get('mensagem')}")
    return data["resultado"]


def get_gas_ids_by_name():
    return {t["Descritivo"]: t["Id"] for t in get_result("GetTiposCombustiveis")}


def get_district_ids():
    return [d["Id"] for d in get_result("GetDistritos")]


def get_district_rows(district_id):
    """
    Get the (station, gas type) price rows of a district, page by page.
    """
    rows = []
    page = 1
    while True:
        result = get_result(
            "PesquisarPostos",
            {
                "idsTiposComb": ",".join(str(i) for i in GAS_TYPES),
                "idDistrito": district_id,
                "qtdPorPagina": PAGE_SIZE,
                "pagina": page,
            },
        )
        rows.extend(result)
        if len(result) < PAGE_SIZE:
            return rows
        page += 1


def is_vending(station_id):
    """
    Check if the station is open 24 hours a day, every day. This is only
    available in the detailed data of the station.
    """
    try:
        timetable = get_result("GetDadosPosto", {"id": station_id}).get("HorarioPosto")
    except RuntimeError as e:
        print(f"Failed to get station {station_id} timetable: {e}", file=sys.stderr)
        return False
    if not timetable:
        return False
    days = ("DiasUteis", "Sabado", "Domingo", "Feriado")
    return all((timetable.get(d) or "").strip() == "Aberto 24 horas" for d in days)


def write_district(rows, gas_ids, writers):
    station_ids = sorted({row["Id"] for row in rows})
    with ThreadPoolExecutor(max_workers=WORKERS) as pool:
        vending = dict(zip(station_ids, pool.map(is_vending, station_ids)))

    for row in rows:
        gas_id = gas_ids.get(row["Combustivel"])
        w = writers.get(gas_id)
        if w is None:
            print(f"Unhandled gas type: {row['Combustivel']}", file=sys.stderr)
            continue
        if row["Latitude"] is None or row["Longitude"] is None:
            continue

        price = row["Preco"].replace("€", "").strip()
        update_time = row["DataAtualizacao"].replace(" ", "T") + ":00Z"
        w.writeStation(
            price,
            update_time,
            row["Longitude"],
            row["Latitude"],
            vending[row["Id"]],
        )


@click.command()
@click.option("-o", "out", help="Directory to write the KML files to", default=".")
def main(out):
    try:
        gas_ids = get_gas_ids_by_name()
        district_ids = get_district_ids()
        writers = create_writers(out)
        for district_id in district_ids:
            # Only the data of one district is in memory at a time
            write_district(get_district_rows(district_id), gas_ids, writers)
    except RuntimeError as e:
        print(e, file=sys.stderr)
        sys.exit(1)

    for w in writers.values():
        w.close()


if __name__ == "__main__":
    main()
