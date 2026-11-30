interface Env {
  DB: D1Database;
  GOOGLE_OAUTH_CLIENT_ID: string;
  GOOGLE_OAUTH_CLIENT_SECRET: string;
  TOKEN_ENCRYPTION_KEY: string;
  APP_BASE_URL: string;
  GOOGLE_REDIRECT_URI: string;
}
interface D1Database { prepare(query: string): any; }
const GOOGLE_AUTH = "https://accounts.google.com/o/oauth2/v2/auth";
const GOOGLE_TOKEN = "https://oauth2.googleapis.com/token";
const GOOGLE_API = "https://health.googleapis.com/v4";
const SCOPES = [
  "https://www.googleapis.com/auth/googlehealth.activity_and_fitness.readonly",
  "https://www.googleapis.com/auth/googlehealth.health_metrics_and_measurements.readonly",
  "https://www.googleapis.com/auth/googlehealth.sleep.readonly"
];
const json = (body: unknown, status = 200, headers: HeadersInit = {}) =>
  new Response(JSON.stringify(body), { status, headers: { "content-type": "application/json", "cache-control": "no-store", ...headers } });
const b64 = (bytes: Uint8Array) => btoa(String.fromCharCode(...bytes)).replace(/\+/g,"-").replace(/\//g,"_").replace(/=+$/,"");
const unb64 = (s: string) => Uint8Array.from(atob(s.replace(/-/g,"+").replace(/_/g,"/")), c=>c.charCodeAt(0));
const random = (n=32) => b64(crypto.getRandomValues(new Uint8Array(n)));
const sha = async (s:string) => b64(new Uint8Array(await crypto.subtle.digest("SHA-256",new TextEncoder().encode(s))));
async function seal(env:Env, value:string) {
  const keyBytes = Uint8Array.from(atob(env.TOKEN_ENCRYPTION_KEY),c=>c.charCodeAt(0));
  const key = await crypto.subtle.importKey("raw",keyBytes,{name:"AES-GCM"},false,["encrypt"]);
  const iv=crypto.getRandomValues(new Uint8Array(12));
  const cipher=await crypto.subtle.encrypt({name:"AES-GCM",iv},key,new TextEncoder().encode(value));
  return b64(new Uint8Array([...iv,...new Uint8Array(cipher)]));
}
async function unseal(env:Env, value:string) {
  const raw=unb64(value), iv=raw.slice(0,12), data=raw.slice(12);
  const keyBytes=Uint8Array.from(atob(env.TOKEN_ENCRYPTION_KEY),c=>c.charCodeAt(0));
  const key=await crypto.subtle.importKey("raw",keyBytes,{name:"AES-GCM"},false,["decrypt"]);
  return new TextDecoder().decode(await crypto.subtle.decrypt({name:"AES-GCM",iv},key,data));
}
async function googleToken(env:Env, code:string) {
  const r=await fetch(GOOGLE_TOKEN,{method:"POST",headers:{"content-type":"application/x-www-form-urlencoded"},body:new URLSearchParams({code,client_id:env.GOOGLE_OAUTH_CLIENT_ID,client_secret:env.GOOGLE_OAUTH_CLIENT_SECRET,redirect_uri:env.GOOGLE_REDIRECT_URI,grant_type:"authorization_code"})});
  if(!r.ok) throw new Error("Google token exchange failed");
  return await r.json() as {access_token:string;refresh_token?:string;expires_in:number;scope:string};
}
async function refreshGoogle(env:Env, refresh:string) {
  const r=await fetch(GOOGLE_TOKEN,{method:"POST",headers:{"content-type":"application/x-www-form-urlencoded"},body:new URLSearchParams({client_id:env.GOOGLE_OAUTH_CLIENT_ID,client_secret:env.GOOGLE_OAUTH_CLIENT_SECRET,refresh_token:refresh,grant_type:"refresh_token"})});
  if(!r.ok) throw new Error("Google token refresh failed");
  return await r.json() as {access_token:string;expires_in:number};
}
async function api(env:Env, access:string, path:string, params:Record<string,string>={}) {
  const u=new URL(GOOGLE_API+path); Object.entries(params).forEach(([k,v])=>u.searchParams.set(k,v));
  const r=await fetch(u,{headers:{authorization:"Bearer "+access,accept:"application/json"}});
  if(!r.ok) throw new Error("Google Health API returned HTTP "+r.status);
  return await r.json();
}
function html(message:string){return new Response("<!doctype html><title>HealthHub</title><p>"+message+"</p>",{headers:{"content-type":"text/html; charset=utf-8"}})}
export default {
 async fetch(req:Request,env:Env):Promise<Response>{
  const u=new URL(req.url), p=u.pathname;
  try {
   if(p==="/healthz") return json({ok:true,service:"HealthHub",stage:"oauth-mcp-foundation"});
   if(p==="/.well-known/oauth-protected-resource" || p==="/.well-known/oauth-protected-resource/mcp")
    return json({resource:u.origin+"/mcp",authorization_servers:[u.origin],scopes_supported:["health.read"],bearer_methods_supported:["header"]});
   if(p==="/.well-known/oauth-authorization-server")
    return json({issuer:u.origin,authorization_endpoint:u.origin+"/authorize",token_endpoint:u.origin+"/token",registration_endpoint:u.origin+"/register",response_types_supported:["code"],grant_types_supported:["authorization_code","refresh_token"],code_challenge_methods_supported:["S256"],token_endpoint_auth_methods_supported:["none"],scopes_supported:["health.read"]});
   if(p==="/register" && req.method==="POST"){
    const b=await req.json() as any; if(!Array.isArray(b.redirect_uris)||!b.redirect_uris.length) return json({error:"invalid_client_metadata"},400);
    const id=random(18); await env.DB.prepare("INSERT INTO oauth_clients(client_id,redirect_uris,created_at) VALUES(?,?,?)").bind(id,JSON.stringify(b.redirect_uris),Date.now()).run();
    return json({client_id:id,client_id_issued_at:Math.floor(Date.now()/1000),redirect_uris:b.redirect_uris,grant_types:["authorization_code","refresh_token"],response_types:["code"],token_endpoint_auth_method:"none"});
   }
   if(p==="/authorize"){
    const client=await env.DB.prepare("SELECT redirect_uris FROM oauth_clients WHERE client_id=?").bind(u.searchParams.get("client_id")).first() as any;
    const redirect=u.searchParams.get("redirect_uri")||"", redirects=client?JSON.parse(client.redirect_uris):[];
    const state=u.searchParams.get("state")||"", challenge=u.searchParams.get("code_challenge")||"";
    if(!client||!redirects.includes(redirect)||u.searchParams.get("code_challenge_method")!=="S256"||!challenge||!state) return json({error:"invalid_request"},400);
    const nonce=random(); await env.DB.prepare("INSERT INTO oauth_states(state,client_id,redirect_uri,client_state,code_challenge,created_at) VALUES(?,?,?,?,?,?)").bind(nonce,u.searchParams.get("client_id"),redirect,state,challenge,Date.now()).run();
    const google=new URL(GOOGLE_AUTH); google.search=new URLSearchParams({client_id:env.GOOGLE_OAUTH_CLIENT_ID,redirect_uri:env.GOOGLE_REDIRECT_URI,response_type:"code",scope:SCOPES.join(" "),access_type:"offline",prompt:"consent",include_granted_scopes:"true",state:nonce}).toString();
    return Response.redirect(google.toString(),302);
   }
   if(p==="/oauth/google/callback"){
    const state=u.searchParams.get("state")||"", code=u.searchParams.get("code");
    const row=await env.DB.prepare("SELECT * FROM oauth_states WHERE state=?").bind(state).first() as any;
    if(!row||Date.now()-row.created_at>600000||!code) return html("Authorization expired. Return to ChatGPT and try again.");
    await env.DB.prepare("DELETE FROM oauth_states WHERE state=?").bind(state).run();
    const tokens=await googleToken(env,code);
    if(!tokens.refresh_token) throw new Error("Google did not return a refresh token. Revoke the previous grant and reconnect with consent.");
    const ident=await fetch(GOOGLE_API+"/users/me/identity",{headers:{authorization:"Bearer "+tokens.access_token}});
    if(!ident.ok) throw new Error("Could not verify Google Health account identity (HTTP "+ident.status+").");
    const identity=await ident.json() as any;
    const subject=String(identity.userId||identity.id||identity.sub||"");
    if(!subject) throw new Error("Google Health identity response did not contain a stable user identifier.");
    const encrypted=await seal(env,tokens.refresh_token);
    await env.DB.prepare("INSERT INTO google_accounts(subject,refresh_token,scopes,updated_at) VALUES(?,?,?,?) ON CONFLICT(subject) DO UPDATE SET refresh_token=excluded.refresh_token,scopes=excluded.scopes,updated_at=excluded.updated_at").bind(subject,encrypted,tokens.scope,Date.now()).run();
    const authCode=random(32);
    await env.DB.prepare("INSERT INTO oauth_codes(code_hash,subject,client_id,redirect_uri,code_challenge,expires_at) VALUES(?,?,?,?,?,?)").bind(await sha(authCode),subject,row.client_id,row.redirect_uri,row.code_challenge,Date.now()+300000).run();
    const back=new URL(row.redirect_uri); back.searchParams.set("code",authCode); back.searchParams.set("state",row.client_state);
    return Response.redirect(back.toString(),302);
   }
   if(p==="/token" && req.method==="POST"){
    const form=new URLSearchParams(await req.text()), grant=form.get("grant_type");
    if(grant==="authorization_code"){
     const code=form.get("code")||"", verifier=form.get("code_verifier")||"";
     const row=await env.DB.prepare("SELECT * FROM oauth_codes WHERE code_hash=?").bind(await sha(code)).first() as any;
     if(!row||row.expires_at<Date.now()||await sha(verifier)!==row.code_challenge||form.get("redirect_uri")!==row.redirect_uri||form.get("client_id")!==row.client_id) return json({error:"invalid_grant"},400);
     await env.DB.prepare("DELETE FROM oauth_codes WHERE code_hash=?").bind(await sha(code)).run();
     const access=random(32), refresh=random(40);
     await env.DB.prepare("INSERT INTO mcp_tokens(token_hash,subject,expires_at) VALUES(?,?,?)").bind(await sha(access),row.subject,Date.now()+3600000).run();
     await env.DB.prepare("INSERT INTO mcp_refresh_tokens(token_hash,subject,client_id,expires_at) VALUES(?,?,?,?)").bind(await sha(refresh),row.subject,row.client_id,Date.now()+2592000000).run();
     return json({access_token:access,token_type:"Bearer",expires_in:3600,refresh_token:refresh,scope:"health.read"});
    }
    if(grant==="refresh_token"){
     const refresh=form.get("refresh_token")||"", row=await env.DB.prepare("SELECT * FROM mcp_refresh_tokens WHERE token_hash=?").bind(await sha(refresh)).first() as any;
     if(!row||row.expires_at<Date.now()||form.get("client_id")!==row.client_id) return json({error:"invalid_grant"},400);
     const access=random(32); await env.DB.prepare("INSERT INTO mcp_tokens(token_hash,subject,expires_at) VALUES(?,?,?)").bind(await sha(access),row.subject,Date.now()+3600000).run();
     return json({access_token:access,token_type:"Bearer",expires_in:3600,scope:"health.read"});
    }
    return json({error:"unsupported_grant_type"},400);
   }
   if(p==="/mcp" && req.method==="POST"){
    const auth=req.headers.get("authorization")||"", token=auth.startsWith("Bearer ")?auth.slice(7):"";
    const session=await env.DB.prepare("SELECT subject FROM mcp_tokens WHERE token_hash=? AND expires_at>?").bind(await sha(token),Date.now()).first() as any;
    if(!session) return json({jsonrpc:"2.0",id:null,error:{code:-32001,message:"Unauthorized"}},401,{"www-authenticate":'Bearer resource_metadata="'+u.origin+'/.well-known/oauth-protected-resource"'});
    const msg=await req.json() as any;
    if(msg.method==="initialize") return json({jsonrpc:"2.0",id:msg.id,result:{protocolVersion:"2025-03-26",capabilities:{tools:{}},serverInfo:{name:"HealthHub",version:"0.1.0"}}});
    if(msg.method==="notifications/initialized") return new Response(null,{status:202});
    if(msg.method==="ping") return json({jsonrpc:"2.0",id:msg.id,result:{}});
    if(msg.method==="tools/list") return json({jsonrpc:"2.0",id:msg.id,result:{tools:[
      {name:"health_connection_status",description:"Check linked Google Health access and source coverage.",inputSchema:{type:"object",properties:{},additionalProperties:false}},
      {name:"list_available_metrics",description:"List supported Google Health metrics and required read scopes.",inputSchema:{type:"object",properties:{},additionalProperties:false}},
      {name:"get_health_data",description:"Retrieve health records for a metric and inclusive ISO dates.",inputSchema:{type:"object",properties:{metric:{type:"string",enum:["steps","distance","active-energy-burned","exercise","heart-rate","heart-rate-variability","daily-resting-heart-rate","daily-heart-rate-variability","oxygen-saturation","daily-respiratory-rate","weight","sleep"]},start_date:{type:"string"},end_date:{type:"string"}},required:["metric","start_date","end_date"],additionalProperties:false}},
      {name:"get_sleep_history",description:"Retrieve sleep sessions for an inclusive ISO date range.",inputSchema:{type:"object",properties:{start_date:{type:"string"},end_date:{type:"string"}},required:["start_date","end_date"],additionalProperties:false}},
      {name:"get_health_overview",description:"Fetch common activity, sleep and vital metrics for an inclusive ISO date range.",inputSchema:{type:"object",properties:{start_date:{type:"string"},end_date:{type:"string"}},required:["start_date","end_date"],additionalProperties:false}}
    ]}});
    if(msg.method==="tools/call"){
     const name=msg.params?.name,args=msg.params?.arguments||{};
     let account=await env.DB.prepare("SELECT refresh_token FROM google_accounts WHERE subject=?").bind(session.subject).first() as any;
     if(!account) throw new Error("Google Health account is not linked.");
     const refresh=await unseal(env,account.refresh_token), google=await refreshGoogle(env,refresh);
     let data:any;
     if(name==="health_connection_status"){
      const identity=await api(env,google.access_token,"/users/me/identity");
      data={connected:true,api:"Google Health API v4",identity_verified:true,source_identity:identity};
     } else if(name==="list_available_metrics"){
      data={metrics:["steps","distance","active-energy-burned","exercise","heart-rate","heart-rate-variability","daily-resting-heart-rate","daily-heart-rate-variability","oxygen-saturation","daily-respiratory-rate","weight","sleep"],note:"Availability depends on records actually synced by each connected source."};
     } else {
      const start=String(args.start_date||""),end=String(args.end_date||"");
      if(!/^\d{4}-\d{2}-\d{2}$/.test(start)||!/^\d{4}-\d{2}-\d{2}$/.test(end)||end<start||Date.parse(end)-Date.parse(start)>366*86400000) throw new Error("Provide valid ISO dates in a range no longer than 366 days.");
      const metric=name==="get_sleep_history"?"sleep":name==="get_health_overview"?null:String(args.metric||"");
      const allowed=["steps","distance","active-energy-burned","exercise","heart-rate","heart-rate-variability","daily-resting-heart-rate","daily-heart-rate-variability","oxygen-saturation","daily-respiratory-rate","weight","sleep"];
      const fetchMetric=async(m:string)=>{
       const next=new Date(end+"T00:00:00Z");next.setUTCDate(next.getUTCDate()+1);
       const fields:any={"steps":"steps.interval.start_time","distance":"distance.interval.start_time","active-energy-burned":"activeEnergyBurned.interval.start_time","exercise":"exercise.interval.civil_start_time","heart-rate":"heartRate.sample_time.physical_time","heart-rate-variability":"heartRateVariability.sample_time.physical_time","daily-resting-heart-rate":"dailyRestingHeartRate.date","daily-heart-rate-variability":"dailyHeartRateVariability.date","oxygen-saturation":"oxygenSaturation.sample_time.physical_time","daily-respiratory-rate":"dailyRespiratoryRate.date","weight":"weight.sample_time.physical_time","sleep":"sleep.interval.end_time"};
       if(!allowed.includes(m)) throw new Error("Unsupported metric: "+m);
       const dateField=["daily-resting-heart-rate","daily-heart-rate-variability","daily-respiratory-rate","exercise"].includes(m);
       const lo=dateField?start:start+"T00:00:00Z",hi=dateField?next.toISOString().slice(0,10):next.toISOString().replace(".000","");
       const filter=fields[m]+' >= "'+lo+'" AND '+fields[m]+' < "'+hi+'"';
       const params:Record<string,string>={pageSize:["sleep","exercise"].includes(m)?"25":"500",filter};
       if(m!=="sleep") params.dataSourceFamily="users/me/dataSourceFamilies/google-sources";
       return await api(env,google.access_token,"/users/me/dataTypes/"+m+"/dataPoints",params);
      };
      if(metric) data=await fetchMetric(metric);
      else {const metrics=["steps","distance","active-energy-burned","sleep","daily-resting-heart-rate","daily-heart-rate-variability","weight"];const pairs=await Promise.all(metrics.map(async m=>{try{return [m,await fetchMetric(m)]}catch(e){return [m,{error:String(e)}]}}));data={start_date:start,end_date:end,metrics:Object.fromEntries(pairs)}}
     }
     return json({jsonrpc:"2.0",id:msg.id,result:{content:[{type:"text",text:JSON.stringify(data)}]}});
    }
    return json({jsonrpc:"2.0",id:msg.id,error:{code:-32601,message:"Method not found"}});
   }
   return json({error:"not_found"},404);
  } catch(e) { return json({error:"server_error",message:e instanceof Error?e.message:"Unexpected error"},500); }
 }
};
