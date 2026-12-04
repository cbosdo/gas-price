#!/usr/bin/python3

# SPDX-FileCopyrightText: 2025 Cédric Bosdonnat <cedric.bosdonnat@gmail.com>
#
# SPDX-License-Identifier: MIT

import os.path
import sys
import tempfile
import time
import xml.etree.ElementTree as ET
from datetime import datetime

import click
import requests

import writer


BASE_URL = "https://energia.serviciosmin.gob.es/ServiciosRESTCarburantes/PreciosCarburantes"
NS = "{http://schemas.datacontract.org/2004/07/ServiciosCarburantes}"
MAX_ATTEMPTS = 6


def create_writers(out_dir):
    os.makedirs(out_dir, exist_ok=True)
    return {
        "Precio_x0020_Gasoleo_x0020_A": writer.KmlWriter(
            os.path.join(out_dir, "diesel.kml"),
            "Spain - Diesel",
            "https://sedeaplicaciones.minetur.gob.es",
            "yellow",
        ),
        "Precio_x0020_Gasoleo_x0020_Premium": writer.KmlWriter(
            os.path.join(out_dir, "diesel-premium.kml"),
            "Spain - Diesel Premium",
            "https://sedeaplicaciones.minetur.gob.es",
            "yellow",
        ),
        "Precio_x0020_Biodiesel": writer.KmlWriter(
            os.path.join(out_dir, "biodiesel.kml"),
            "Spain - Biodiesel",
            "https://sedeaplicaciones.minetur.gob.es",
            "yellow",
        ),
        "Precio_x0020_Bioetanol": writer.KmlWriter(
            os.path.join(out_dir, "e85.kml"),
            "Spain - E85",
            "https://sedeaplicaciones.minetur.gob.es",
            "cyan",
        ),
        "Precio_x0020_Gasolina_x0020_98_x0020_E10": writer.KmlWriter(
            os.path.join(out_dir, "e10.kml"),
            "Spain - SP98E10",
            "https://sedeaplicaciones.minetur.gob.es",
            "lime",
        ),
        "Precio_x0020_Gasolina_x0020_98_x0020_E5": writer.KmlWriter(
            os.path.join(out_dir, "sp98.kml"),
            "Spain - SP98",
            "https://sedeaplicaciones.minetur.gob.es",
            "green",
        ),
        "Precio_x0020_Gasolina_x0020_95_x0020_E10": writer.KmlWriter(
            os.path.join(out_dir, "sp95e10.kml"),
            "Spain - SP95E10",
            "https://sedeaplicaciones.minetur.gob.es",
            "green",
        ),
        "Precio_x0020_Gasolina_x0020_95_x0020_E5": writer.KmlWriter(
            os.path.join(out_dir, "sp95.kml"),
            "Spain - SP95",
            "https://sedeaplicaciones.minetur.gob.es",
            "green",
        ),
        "Precio_x0020_Gasolina_x0020_95_x0020_E5_x0020_Premium": writer.KmlWriter(
            os.path.join(out_dir, "sp95-premium.kml"),
            "Spain - SP95 Premium",
            "https://sedeaplicaciones.minetur.gob.es",
            "green",
        ),
        "Precio_x0020_Gases_x0020_licuados_x0020_del_x0020_petróleo": writer.KmlWriter(
            os.path.join(out_dir, "gplc.kml"),
            "Spain - GPLc",
            "https://sedeaplicaciones.minetur.gob.es",
            "blue",
        ),
        "Precio_x0020_Gas_x0020_Natural_x0020_Licuado": writer.KmlWriter(
            os.path.join(out_dir, "lng.kml"),
            "Spain - LNG",
            "https://sedeaplicaciones.minetur.gob.es",
            "blue",
        ),
        "Precio_x0020_Gas_x0020_Natural_x0020_Comprimido": writer.KmlWriter(
            os.path.join(out_dir, "cng.kml"),
            "Spain - CNG",
            "https://sedeaplicaciones.minetur.gob.es",
            "blue",
        ),
        "Precio_x0020_Hidrogeno": writer.KmlWriter(
            os.path.join(out_dir, "h.kml"),
            "Spain - Hydrogen",
            "https://sedeaplicaciones.minetur.gob.es",
            "blue",
        ),
    }


def parse_xml(xml_file, writers):
    """
    Stream the stations of an XML file into the writers.

    The elements are discarded as soon as they have been processed to keep
    the memory usage flat whatever the size of the file is.
    """
    ns = NS
    update_time = ""
    for _, element in ET.iterparse(xml_file):
        if element.tag == ns + "Fecha":
            dt = datetime.strptime(element.text, "%d/%m/%Y %H:%M:%S")
            update_time = dt.isoformat() + "Z"
        elif element.tag == ns + "EESSPrecio":
            try:
                if element.find(ns + "Tipo_x0020_Venta").text != "P":
                    # Ignore shops not for individuals
                    continue

                lat = float(element.find(ns + "Latitud").text.replace(",", "."))
                lon = float(
                    element.find(
                        ns + "Longitud_x0020__x0028_WGS84_x0029_"
                    ).text.replace(",", ".")
                )
                timetable = element.find(ns + "Horario").text
                vending = timetable == "L-D: 24H"

                for tag_name, w in writers.items():
                    price = element.find(ns + tag_name)
                    if price is not None and price.text is not None:
                        w.writeStation(price.text, update_time, lon, lat, vending)
            finally:
                element.clear()
        else:
            continue


def download(url, dest):
    """
    Download the URL to the dest file object, retrying on failures like the 503
    the server often returns. The dest file is truncated before each attempt.
    """
    last_error = ""
    for attempt in range(MAX_ATTEMPTS):
        if attempt > 0:
            time.sleep(2**attempt)
        dest.seek(0)
        dest.truncate()
        try:
            with requests.get(
                url, headers={"Accept": "text/xml"}, stream=True, timeout=60
            ) as req:
                if req.status_code != 200:
                    last_error = f"HTTP {req.status_code}"
                    continue
                for chunk in req.iter_content(chunk_size=64 * 1024):
                    if chunk:
                        dest.write(chunk)
            dest.flush()
            dest.seek(0)
            return
        except requests.RequestException as e:
            last_error = str(e)
    raise RuntimeError(
        f"failed to download {url} after {MAX_ATTEMPTS} attempts: {last_error}"
    )


def get_province_ids():
    with tempfile.TemporaryFile() as tmp:
        download(f"{BASE_URL}/Listados/Provincias/", tmp)
        return [
            element.text
            for _, element in ET.iterparse(tmp)
            if element.tag == NS + "IDPovincia" and element.text
        ]


@click.command()
@click.option("-i", "file_in", help="Gas price XML file to use instead of downloading")
@click.option("-o", "out", help="Directory to write the KML files to", default=".")
def main(file_in, out):
    if file_in is not None:
        writers = create_writers(out)
        with open(file_in, "rb") as xml_file:
            parse_xml(xml_file, writers)
    else:
        try:
            # The full list often fails with a 503: get the data province by province
            province_ids = get_province_ids()
            writers = create_writers(out)
            for province_id in province_ids:
                # Only one province is on disk and parsed at a time
                with tempfile.TemporaryFile() as tmp:
                    download(
                        f"{BASE_URL}/EstacionesTerrestres/FiltroProvincia/{province_id}",
                        tmp,
                    )
                    parse_xml(tmp, writers)
        except RuntimeError as e:
            print(e, file=sys.stderr)
            sys.exit(1)

    for w in writers.values():
        w.close()


if __name__ == "__main__":
    main()
