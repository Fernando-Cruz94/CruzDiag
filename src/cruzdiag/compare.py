"""Extra network tests of the technician: other DNS servers and their own sites.

The client edition does not include this module. The addresses and sites are only shown on
screen; they never reach the report, and the log only gets counts.
"""

import http.client
import socket
import ssl
import urllib.error
import urllib.request
from collections.abc import Callable, Iterable
from concurrent.futures import ThreadPoolExecutor

import dns.exception
import dns.message
import dns.query
import dns.rcode

from cruzdiag.crash import log
from cruzdiag.network import _NoRedirect

NAME = "www.microsoft.com"
PORT, WAIT, TRIES = 53, 2, 2  # A single question can get lost on the way.
SITE_WAIT = 6


def ask_servers(servers: Iterable[str]) -> dict[str, bool]:
    """Whether each DNS server finds a known page. Nothing in Windows is changed."""
    answers = _together(servers, _finds)
    log.info("other DNS servers: %s of %s answered", sum(answers.values()), len(answers))
    return answers


def open_sites(sites: Iterable[str]) -> dict[str, str]:
    """What happened with each site: open, error, certificate, no_name or no_answer."""
    answers = _together(sites, _open)
    count = sum(answer == "open" for answer in answers.values())
    log.info("own sites: %s of %s open", count, len(answers))
    return answers


def _together(items: Iterable[str], run: Callable) -> dict:
    items = list(items)
    with ThreadPoolExecutor(max(1, len(items))) as pool:
        return dict(zip(items, pool.map(run, items), strict=True))


def _finds(server: str) -> bool:
    for _ in range(TRIES):
        try:
            question = dns.message.make_query(NAME, "A")
            answer, _ = dns.query.udp_with_fallback(question, server, WAIT, PORT)
            return answer.rcode() == dns.rcode.NOERROR and bool(answer.answer)
        except (OSError, EOFError, dns.exception.DNSException):
            continue
    return False


def _open(site: str) -> str:
    try:
        # Only the start of the answer is read. A page that asks to sign in also works.
        with urllib.request.build_opener(_NoRedirect).open(site, timeout=SITE_WAIT):
            return "open"
    except urllib.error.HTTPError as error:
        return "open" if error.code < 500 else "error"
    except urllib.error.URLError as error:
        if isinstance(error.reason, ssl.SSLCertVerificationError):
            return "certificate"
        return "no_name" if isinstance(error.reason, socket.gaierror) else "no_answer"
    except (OSError, ValueError, http.client.HTTPException):
        return "no_answer"
