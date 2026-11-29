import { timingSafeEqual } from "node:crypto";
import { NextRequest } from "next/server";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

const uuid = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
const effects = ["closed", "reduced_capacity", "unchanged", "restore_access"];
const labels: Record<string, string> = {closed:"Cierre hipotético", reduced_capacity:"Capacidad reducida", unchanged:"Sin cambio", restore_access:"Restaurar acceso", monitor:"Monitorear", review_detour:"Revisar desvío", review_access:"Revisar acceso", low:"Baja", medium:"Media", high:"Alta", critical:"Crítica", rules:"Reglas", qwen:"Qwen", laya:"Laya", not_requested:"No solicitado", not_configured:"No configurado", skipped:"Omitido por política", success:"Completado", fallback:"Respaldo por reglas"};
const esc = (value: unknown) => String(value ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c] ?? c));
const label = (value: string) => labels[value] ?? value;
const security = {"Cache-Control":"no-store", "Content-Security-Policy":"default-src 'none'; style-src 'unsafe-inline'; form-action 'self'; frame-ancestors 'none'; base-uri 'none'", "X-Content-Type-Options":"nosniff", "Referrer-Policy":"no-referrer"};
function authorized(request: NextRequest): Response | null {
  const password = process.env.NEXUS_OPERATOR_PASSWORD;
  const token = process.env.NEXUS_OPERATOR_TOKEN;
  if (process.env.NEXUS_OPERATOR_PANEL !== "true" || !password || password.length < 20 || !token) return new Response("No disponible", {status:404,headers:security});
  const header = request.headers.get("authorization") ?? "";
  const expected = Buffer.from("Basic " + Buffer.from("operator:" + password).toString("base64"));
  const actual = Buffer.from(header);
  if (actual.length !== expected.length || !timingSafeEqual(actual,expected)) return new Response("Acceso reservado", {status:401,headers:{...security,"WWW-Authenticate":'Basic realm="NEXUS Operator", charset="UTF-8"'}});
  return null;
}

type EventItem = {id:string; title:string; status:string; source:string};
type Candidates = {candidates:{segment_id:string;association:string}[];candidates_total:number;has_more:boolean};
type Recommendation = {segment_id:string;origin_node:string;target_node:string;action:string;note:string;review_priority:string;decision_source:string;policy_reasons:string[]};
type Execution = {status:string;model?:string;reason?:string;elapsed_ms?:number;inference_verified:boolean};
type Published = {event_id:string;title:string;scenario_id:string};
type Result = {event_id:string;scenario_id:string;map_geometry?: {type:string;features:unknown[];omitted:number}|null; report:{computed_summary:string;summary:string;source:string;model?:string;rendering:string;focus:string;focus_source:string}; rules:Recommendation[];recommendations:Recommendation[];metrics:{evaluated_directions:number;lost_connections:number;recovered_connections:number};model_execution:{decision:Execution;generator:Execution};notification:{body:string;delivery_allowed:false};limitations:string[];assumptions:string[];analysis:{results:{segment_id:string;cost_change_pct:number|null;before:{distance_m:number}|null;after:{distance_m:number;segment_ids:string[]}|null}[]}};

async function core<T>(path:string, body?:unknown):Promise<T> {
  const url = new URL(process.env.CORE_BASE_URL ?? "http://127.0.0.1:8000");
  if (!["http:","https:"].includes(url.protocol)) throw Error("Core no configurado");
  const [pathname, search] = path.split("?");
  url.pathname = pathname;
  url.search = search ?? "";
  const response = await fetch(url,{method:body===undefined?"GET":"POST",headers:{"Authorization":"Bearer "+process.env.NEXUS_OPERATOR_TOKEN,"Content-Type":"application/json"},body:body===undefined?undefined:JSON.stringify(body),cache:"no-store",redirect:"error",signal:AbortSignal.timeout(45000)});
  if (!response.ok) { const detail = await response.json().catch(()=>null); throw Error("Core respondió HTTP "+response.status+(typeof detail?.detail==="string"?" · "+detail.detail.slice(0,300):"")); }
  return await response.json() as T;
}
function page(content:string,status=200) {
  return new Response('<!doctype html><html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>NEXUS · Operador</title><style>body{background:#020617;color:#e2e8f0;font:16px system-ui;margin:0}main{max-width:950px;margin:auto;padding:24px}section{border:1px solid #334155;border-radius:12px;padding:20px;margin:16px 0;background:#0f172a}h1,h2{color:#67e8f9}a{color:#67e8f9}label{display:block;margin:10px 0}select,input,button{font:inherit;padding:8px;background:#1e293b;color:#f8fafc;border:1px solid #64748b;border-radius:6px;max-width:100%}button{background:#0e7490;cursor:pointer}li{margin:8px 0;overflow-wrap:anywhere}small{color:#94a3b8} .notice{color:#fcd34d}</style></head><body><main><h1>NEXUS · SuperIntelligence</h1><p class="notice">Operación reservada · Simulación hipotética · No modifica calles ni envía avisos.</p>'+content+'</main></body></html>',{status,headers:{...security,"Content-Type":"text/html; charset=utf-8"}});
}
function resultView(r:Result) {
  const recs = (items:Recommendation[]) => '<ul>'+items.map(x=>'<li><strong>'+esc(label(x.action))+'</strong> · '+esc(label(x.review_priority))+' · '+esc(label(x.decision_source))+'<br>'+esc(x.note)+'<br><small>Tramo '+esc(x.segment_id)+' · '+esc(x.origin_node)+' → '+esc(x.target_node)+' · '+esc(x.policy_reasons.join(", "))+'</small></li>').join("")+'</ul>';
  const mapData = r.map_geometry?.features.length ? encodeURIComponent(JSON.stringify({geometry:r.map_geometry,paths:r.analysis.results.flatMap(x=>x.after?[x.after.segment_ids]:[]),metrics:r.metrics,source:r.report.focus_source,verified:r.model_execution.generator.inference_verified})) : "";
  const mapLink = mapData.length && mapData.length < 65000 ? '<p><a href="/#scenario='+esc(mapData)+'">Visualizar afectación en mapa →</a></p>' : '<p>Geometría no disponible para visualizar este escenario.</p>';
  const publication = r.map_geometry?.features.length ? '<form method="post" action="/operator"><input type="hidden" name="event" value="'+esc(r.event_id)+'"><input type="hidden" name="scenario" value="'+esc(r.scenario_id)+'"><button name="action" value="publish">Publicar simulación en NEXUS</button></form><p class="notice">Publica solo la hipótesis calculada, no un cierre real.</p>' : '';
  return publication+mapLink+'<section><h2>Resultado calculado</h2><p>'+esc(r.report.computed_summary)+'</p><p>Sentidos evaluados: '+esc(r.metrics.evaluated_directions)+' · Conexiones perdidas: '+esc(r.metrics.lost_connections)+' · Recuperadas: '+esc(r.metrics.recovered_connections)+'</p><ul>'+r.analysis.results.map(x=>'<li>'+esc(x.segment_id)+' · Cambio de costo ponderado: '+esc(x.cost_change_pct===null?"No comparable":x.cost_change_pct+"%")+' · Distancia antes: '+esc(x.before?.distance_m??"Sin ruta")+' · Después: '+esc(x.after?.distance_m??"Sin ruta")+' (m cuando existe ruta)</li>').join("")+'</ul><h2>Reglas deterministas</h2>'+recs(r.rules)+'<h2>Recomendaciones aceptadas</h2>'+recs(r.recommendations)+'</section><section><h2>Explicación basada en resultados calculados</h2><p>'+esc(r.report.summary)+'</p><p>Selección de enfoque: '+esc(label(r.report.focus_source))+' '+esc(r.report.model)+' · '+esc(r.report.focus)+'</p><p>Texto construido mediante plantillas controladas; requiere revisión.</p>'+Object.entries(r.model_execution).map(([k,v])=>'<p>'+esc(k)+': '+esc(label(v.status))+' · Inferencia verificada: '+(v.inference_verified?"Sí":"No")+' · '+esc(v.reason??"")+' '+esc(v.elapsed_ms===undefined||v.elapsed_ms===null?"":v.elapsed_ms+" ms")+'</p>').join("")+'<h2>Borrador de aviso (sin envío)</h2><p>'+esc(r.notification.body)+'</p><h2>Supuestos y límites</h2><ul>'+[...r.assumptions,...r.limitations].map(x=>'<li>'+esc(x)+'</li>').join("")+'</ul></section>';
}
export async function GET(request:NextRequest) {
  const denied=authorized(request); if(denied)return denied;
  try {
    const events=await core<EventItem[]>("/events");
    const published=await core<Published[]>("/published-scenarios");
    const id=request.nextUrl.searchParams.get("event")??"";
    const offset=Number(request.nextUrl.searchParams.get("offset")??"0");
    if(!Number.isSafeInteger(offset)||offset<0||offset>100000)return page("Página inválida",400);
    let html='<section><h2>Seleccionar incidente</h2><form method="get"><label>Incidente <select name="event" required><option value="">Seleccionar</option>'+events.map(e=>'<option value="'+esc(e.id)+'" '+(e.id===id?"selected":"")+'>'+esc(e.title)+' · '+esc(e.status)+'</option>').join("")+'</select></label><button>Consultar candidatos</button></form></section>';
    if(id && uuid.test(id)) {
      const data=await core<Candidates>("/events/"+id+"/scenario-candidates?limit=100&offset="+offset);
      html+='<section><h2>Hipótesis de evaluación</h2><p>'+esc(data.candidates_total)+' candidatos; selecciona explícitamente entre uno y diez.</p><form method="post" action="/operator"><input type="hidden" name="event" value="'+esc(id)+'">'+data.candidates.map(x=>'<label><input type="checkbox" name="segment" value="'+esc(x.segment_id)+'"> '+esc(x.segment_id)+' · '+esc(x.association)+'</label>').join("")+'<label>Efecto para los segmentos elegidos <select name="effect">'+effects.map(x=>'<option value="'+x+'">'+esc(label(x))+'</option>').join("")+'</select></label><label><input type="checkbox" name="historical"> Evaluación histórica</label><label><input type="checkbox" name="models"> Solicitar modelos</label><button '+(data.candidates.length?"":"disabled")+'>Evaluar escenario</button></form><p>Baseline explícito vacío: se suponen normales los demás segmentos.</p><p>'+(offset>0?'<a href="?event='+esc(id)+'&amp;offset='+Math.max(0,offset-100)+'">Anterior</a> ':'')+(data.has_more?'<a href="?event='+esc(id)+'&amp;offset='+(offset+100)+'">Siguiente</a>':'')+'</p></section>';
    }
    html+='<section><h2>Simulaciones publicadas</h2>'+published.map(p=>'<form method="post" action="/operator"><input type="hidden" name="event" value="'+esc(p.event_id)+'"><label>'+esc(p.title)+'</label><button name="action" value="withdraw">Retirar simulación</button></form>').join("")+'<p><a href="/">Abrir mapa principal</a></p></section>';
    return page(html);
  } catch(error){return page('<p>'+esc(error instanceof Error?error.message:"Core no disponible")+'</p><a href="/operator">Volver</a>',502);}
}
export async function POST(request:NextRequest) {
  const denied=authorized(request); if(denied)return denied;
  if(request.headers.get("sec-fetch-site")!=="same-origin" || !request.headers.get("content-type")?.startsWith("application/x-www-form-urlencoded"))return page("Solicitud no autorizada",403);
  try {
    const reader=request.body?.getReader(); if(!reader)return page("Solicitud vacía",400);
    const decoder=new TextDecoder(); let raw="",size=0;
    while(true){const {done,value}=await reader.read();if(done)break;size+=value.byteLength;if(size>16384){await reader.cancel();return page("Solicitud demasiado grande",413);}raw+=decoder.decode(value,{stream:true});}
    raw+=decoder.decode();
    const form=new URLSearchParams(raw);
    const id=form.get("event")??"", effect=form.get("effect")??"", segments=form.getAll("segment");
    const action=form.get("action");
    if(action==="publish"||action==="withdraw"){
      const scenario=form.get("scenario")??"";
      if(!uuid.test(id)||(action==="publish"&&!uuid.test(scenario)))return page("Solicitud inválida",422);
      await core("/published-scenarios/"+id+(action==="publish"?"/"+scenario+"/publish":"/withdraw"),{});
      return page('<section><h2>'+ (action==="publish"?"Simulación publicada":"Simulación retirada") +'</h2><p>El mapa principal se actualiza automáticamente.</p><a href="/">Abrir mapa principal</a> · <a href="/operator">Volver al panel</a></section>');
    }
    if(!uuid.test(id)||!effects.includes(effect)||segments.length<1||segments.length>10||new Set(segments).size!==segments.length||segments.some(x=>!x||x.length>256))return page('<p>Selecciona entre uno y diez segmentos válidos.</p><a href="/operator">Volver</a>',422);
    const result=await core<Result>("/events/"+id+"/evaluate",{scenario_id:crypto.randomUUID(),changes:segments.map(segment_id=>({segment_id,effect})),baseline:{},historical:form.has("historical"),use_models:form.has("models"),congestion_factor:2});
    return page('<a href="/operator?event='+esc(id)+'">Nueva evaluación</a>'+resultView(result));
  }catch(error){return page('<p>'+esc(error instanceof Error?error.message:"Core no disponible")+'</p><a href="/operator">Volver</a>',502);}
}
