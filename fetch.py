# SPDX-FileCopyrightText: 2026 Cédric Bosdonnat <cedric.bosdonnat@gmail.com>
#
# SPDX-License-Identifier: MIT

"""
Helpers to reliably get data from government servers that frequently answer
with errors like 503.
"""

import contextlib
import tempfile
import time

import requests

MAX_ATTEMPTS = 6


def fetch(url, handler, headers=None, params=None):
    """
    Call `handler(response)` with the streamed response of a GET request.

    The request is retried with an exponential backoff on network errors,
    non-200 status codes and when the handler fails with a request or value
    error (truncated or invalid body). A RuntimeError is raised once all the
    attempts have failed. The handler needs to be able to restart from scratch.
    """
    last_error = ""
    for attempt in range(MAX_ATTEMPTS):
        if attempt > 0:
            time.sleep(2**attempt)
        try:
            with requests.get(
                url, headers=headers, params=params, stream=True, timeout=60
            ) as req:
                if req.status_code != 200:
                    last_error = f"HTTP {req.status_code}"
                    continue
                return handler(req)
        except (requests.RequestException, ValueError) as e:
            last_error = str(e)
    raise RuntimeError(
        f"failed to download {url} after {MAX_ATTEMPTS} attempts: {last_error}"
    )


def download(url, dest, headers=None, params=None):
    """
    Download the URL to the dest file object without loading it in memory.
    The file is rewound at the end, ready to be read.
    """

    def write(req):
        dest.seek(0)
        dest.truncate()
        for chunk in req.iter_content(chunk_size=64 * 1024):
            if chunk:
                dest.write(chunk)
        dest.flush()
        dest.seek(0)

    fetch(url, write, headers=headers, params=params)


def get_json(url, params=None):
    """
    Get a JSON document. Only meant for reasonably small documents.
    """
    return fetch(url, lambda req: req.json(), params=params)


@contextlib.contextmanager
def open_or_download(path, url, headers=None, params=None):
    """
    Open the local binary file if a path is given, or download the URL to a
    temporary file that is removed on exit.
    """
    if path is not None:
        with open(path, "rb") as f:
            yield f
    else:
        with tempfile.TemporaryFile() as tmp:
            download(url, tmp, headers=headers, params=params)
            yield tmp
