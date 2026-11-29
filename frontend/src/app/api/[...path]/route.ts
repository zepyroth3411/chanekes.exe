import { NextRequest, NextResponse } from "next/server";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

type Context = { params: Promise<{ path: string[] }> };

async function proxy(request: NextRequest, { params }: Context) {
  const { path } = await params;
  if (!path?.length || !["roads", "events", "health", "presence", "published-scenarios"].includes(path[0])) {
    return NextResponse.json({ detail: "Ruta inexistente" }, { status: 404 });
  }

  if (path[0] === "published-scenarios" && (path.length !== 1 || !["GET","HEAD"].includes(request.method))) {
    return NextResponse.json({ detail: "Ruta interna" }, { status: 403 });
  }

  if (path[0] === "events" && path.length >= 3 && ["observations", "scenario-candidates", "evaluate"].includes(path[2])) {
    return NextResponse.json({ detail: "Ruta interna" }, { status: 403 });
  }

  const isWrite = !["GET", "HEAD"].includes(request.method);
  // The legacy POST impact endpoint only computes affected segments; it never writes.
  const readOnlyImpact = request.method === "POST"
    && path.length === 3
    && path[0] === "events"
    && /^[0-9a-f-]{36}$/i.test(path[1])
    && path[2] === "impact";
  const limitedPublicReport = request.method === "POST"
    && path.length === 2
    && path[0] === "events"
    && path[1] === "public"
    && process.env.NEXUS_PUBLIC_REPORTS === "true";
  const presenceHeartbeat = request.method === "POST"
    && path.length === 1
    && path[0] === "presence";
  if (isWrite && !readOnlyImpact && !presenceHeartbeat && !limitedPublicReport && process.env.NODE_ENV === "production" && process.env.NEXUS_DEMO_WRITES !== "true") {
    return NextResponse.json(
      { detail: "Modo público de solo lectura: las simulaciones no pueden modificarse" },
      { status: 403 },
    );
  }

  const coreBase = process.env.CORE_BASE_URL ?? "http://127.0.0.1:8000";
  let url: URL;
  try {
    url = new URL(coreBase);
    if (!["http:", "https:"].includes(url.protocol)) throw new Error("Protocolo inválido");
    url.pathname = "/" + path.map(encodeURIComponent).join("/");
    url.search = request.nextUrl.search;
  } catch {
    return NextResponse.json({ detail: "NEXUS Core no configurado" }, { status: 503 });
  }

  const headers = new Headers();
  const contentType = request.headers.get("content-type");
  if (contentType) headers.set("content-type", contentType);
  headers.set("accept", "application/json");

  try {
    const response = await fetch(url, {
      method: request.method,
      headers,
      body: isWrite ? await request.arrayBuffer() : undefined,
      cache: "no-store",
      redirect: "manual",
      signal: request.signal,
    });
    // No exponemos redirecciones con direcciones privadas de Railway.
    if (response.status >= 300 && response.status < 400) {
      return NextResponse.json({ detail: "NEXUS Core devolvió una redirección inesperada" }, { status: 502 });
    }
    const resultHeaders = new Headers({ "Cache-Control": "no-store" });
    const responseType = response.headers.get("content-type");
    if (responseType) resultHeaders.set("content-type", responseType);
    return new NextResponse(response.body, { status: response.status, headers: resultHeaders });
  } catch {
    return NextResponse.json({ detail: "NEXUS Core no disponible" }, { status: 502 });
  }
}

export const GET = proxy;
export const POST = proxy;
export const PATCH = proxy;
