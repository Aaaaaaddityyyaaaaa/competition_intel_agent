from __future__ import annotations

import socket
import logging

logger = logging.getLogger(__name__)


def domain_resolves(domain: str) -> bool:
   
    if not domain:
        return False
    
    clean = domain.strip().lower()
    clean = clean.replace("https://", "").replace("http://", "")
    clean = clean.split("/")[0]

    try:
        socket.gethostbyname(clean)
        return True
    except (socket.gaierror, UnicodeError) as exc:
        logger.info("Domain did not resolve: %s (%s)", domain, exc)
        return False


def normalize_domain(domain: str) -> str:
    
    if not domain:
        return ""
    clean = domain.strip().lower()
    clean = clean.replace("https://", "").replace("http://", "")
    clean = clean.split("/")[0]
    clean = clean.replace("www.", "")
    return clean
