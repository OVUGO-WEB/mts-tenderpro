"""
Cloudflare Container Entrypoint for MTS TenderPro API

This is the minimal Cloudflare Workers wrapper that proxies all requests
to the FastAPI container. No code rewrite — just a thin proxy layer.

Cloudflare Containers run our existing FastAPI app as-is. This entrypoint
handles the Worker → Container handoff.
"""

import json
import urllib.request
import urllib.error
import os


# Container port — FastAPI runs on 8000 inside the container
CONTAINER_PORT = 8000
CONTAINER_HOST = "http://127.0.0.1:8000"


async def fetch(request, env, ctx):
    """Proxy incoming Worker requests to the containerized FastAPI app."""
    url = request.url
    method = request.method

    # Build the upstream URL
    upstream_url = url.replace(
        url.split("//")[0] + "//" + url.split("//")[1].split("/")[0],
        CONTAINER_HOST,
        1,
    )

    # Read body for non-GET requests
    body = None
    if method not in ("GET", "HEAD", "OPTIONS"):
        try:
            body = await request.arrayBuffer()
        except Exception:
            pass

    # Build headers (forward all except Host)
    headers = {}
    for key, value in request.headers:
        if key.lower() not in ("host", "content-length"):
            headers[key] = value

    # Create the upstream request
    req = urllib.request.Request(
        upstream_url,
        data=body,
        headers=headers,
        method=method,
    )

    try:
        with urllib.request.urlopen(req, timeout=60) as response:
            resp_body = response.read()
            resp_headers = dict(response.headers)
            return Response(resp_body, status=response.status, headers=resp_headers)
    except urllib.error.HTTPError as e:
        resp_body = e.read()
        return Response(resp_body, status=e.code, headers=dict(e.headers))
    except Exception as e:
        return Response(
            json.dumps({"detail": f"Container unavailable: {str(e)}"}),
            status=503,
            headers={"content-type": "application/json"},
        )


# Cloudflare Worker interface
async def on_fetch(request, env, ctx):
    return await fetch(request, env, ctx)
