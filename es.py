#!/usr/bin/python3

# SPDX-FileCopyrightText: 2025 Cédric Bosdonnat <cedric.bosdonnat@gmail.com>
#
# SPDX-License-Identifier: MIT

import os.path
import sys
import tempfile
import xml.etree.ElementTree as ET
from datetime import datetime

import click

import writer
from fetch import download


BASE_URL = "https://energia.serviciosmin.gob.es/ServiciosRESTCarburantes/PreciosCarburantes"
XML_HEADERS = {"Accept": "text/xml"}
NS = "{http://schemas.datacontract.org/2004/07/ServiciosCarburantes}"
SOURCE = "https://sedeaplicaciones.minetur.gob.es"

# XML tag -> (file name, KML title, color)
GAS_TYPES = {
    "Precio_x0020_Gasoleo_x0020_A": ("diesel.kml", "Spain - Diesel", "yellow"),
    "Precio_x0020_Gasoleo_x0020_Premium": ("diesel-premium.kml", "Spain - Diesel Premium", "yellow"),
    "Precio_x0020_Biodiesel": ("biodiesel.kml", "Spain - Biodiesel", "yellow"),
    "Precio_x0020_Bioetanol": ("e85.kml", "Spain - E85", "cyan"),
    "Precio_x0020_Gasolina_x0020_98_x0020_E10": ("e10.kml", "Spain - SP98E10", "lime"),
    "Precio_x0020_Gasolina_x0020_98_x0020_E5": ("sp98.kml", "Spain - SP98", "green"),
    "Precio_x0020_Gasolina_x0020_95_x0020_E10": ("sp95e10.kml", "Spain - SP95E10", "green"),
    "Precio_x0020_Gasolina_x0020_95_x0020_E5": ("sp95.kml", "Spain - SP95", "green"),
    "Precio_x0020_Gasolina_x0020_95_x0020_E5_x0020_Premium": ("sp95-premium.kml", "Spain - SP95 Premium", "green"),
    "Precio_x0020_Gases_x0020_licuados_x0020_del_x0020_petróleo": ("gplc.kml", "Spain - GPLc", "blue"),
    "Precio_x0020_Gas_x0020_Natural_x0020_Licuado": ("lng.kml", "Spain - LNG", "blue"),
    "Precio_x0020_Gas_x0020_Natural_x0020_Comprimido": ("cng.kml", "Spain - CNG", "blue"),
    "Precio_x0020_Hidrogeno": ("h.kml", "Spain - Hydrogen", "blue"),
}


def create_writers(out_dir):
    os.makedirs(out_dir, exist_ok=True)
    return {
        tag: writer.KmlWriter(os.path.join(out_dir, filename), title, SOURCE, color)
        for tag, (filename, title, color) in GAS_TYPES.items()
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


def get_province_ids():
    with tempfile.TemporaryFile() as tmp:
        download(f"{BASE_URL}/Listados/Provincias/", tmp, headers=XML_HEADERS)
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
                        headers=XML_HEADERS,
                    )
                    parse_xml(tmp, writers)
        except RuntimeError as e:
            print(e, file=sys.stderr)
            sys.exit(1)

    for w in writers.values():
        w.close()


if __name__ == "__main__":
    main()
