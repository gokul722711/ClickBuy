import { NextResponse } from "next/server";

const CONFIGURED_API_BASE = (
  process.env.NEXT_PUBLIC_API_BASE_URL || "http://127.0.0.1:8000/api/v1"
).replace(/\/+$/, "");

let backendOrigin = "http://127.0.0.1:8000";
try {
  backendOrigin = new URL(CONFIGURED_API_BASE).origin;
} catch {
  backendOrigin = "http://127.0.0.1:8000";
}

async function proxyRequest(request) {
  // Preserve exact pathname (including Django's required trailing slash) and query string
  const targetUrl = `${backendOrigin}${request.nextUrl.pathname}${request.nextUrl.search}`;

  const forwardHeaders = new Headers();
  for (const name of [
    "accept",
    "content-type",
    "cookie",
    "x-csrftoken",
    "x-vendor-id",
    "idempotency-key",
    "accept-language",
  ]) {
    const val = request.headers.get(name);
    if (val) {
      forwardHeaders.set(name, val);
    }
  }
  forwardHeaders.set("origin", request.nextUrl.origin);
  const referer = request.headers.get("referer");
  if (referer) {
    forwardHeaders.set("referer", referer);
  }

  const hasBody = !["GET", "HEAD"].includes(request.method.toUpperCase());
  const body = hasBody ? await request.arrayBuffer() : undefined;

  const upstream = await fetch(targetUrl, {
    method: request.method,
    headers: forwardHeaders,
    body,
    redirect: "manual",
  });

  const responseHeaders = new Headers();
  const contentType = upstream.headers.get("content-type");
  if (contentType) responseHeaders.set("content-type", contentType);
  const contentDisposition = upstream.headers.get("content-disposition");
  if (contentDisposition) {
    responseHeaders.set("content-disposition", contentDisposition);
  }

  if (typeof upstream.headers.getSetCookie === "function") {
    for (const cookie of upstream.headers.getSetCookie()) {
      responseHeaders.append("set-cookie", cookie);
    }
  } else {
    const rawCookie = upstream.headers.get("set-cookie");
    if (rawCookie) responseHeaders.set("set-cookie", rawCookie);
  }

  return new NextResponse(upstream.body, {
    status: upstream.status,
    headers: responseHeaders,
  });
}

export async function GET(request) {
  return proxyRequest(request);
}

export async function POST(request) {
  return proxyRequest(request);
}

export async function PUT(request) {
  return proxyRequest(request);
}

export async function PATCH(request) {
  return proxyRequest(request);
}

export async function DELETE(request) {
  return proxyRequest(request);
}

export async function OPTIONS(request) {
  return proxyRequest(request);
}
