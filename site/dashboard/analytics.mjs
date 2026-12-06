// Mediciones sobre cuota publicada. No supone distribuciones ni retorno total.
export const DAY = 86400000;
export const MIN_MONTHS = 12;
export const isoTime = d => Date.parse(d + 'T00:00:00Z');
export const days = (a,b) => Math.round((isoTime(b)-isoTime(a))/DAY);
export const mean = x => x.length ? x.reduce((a,b)=>a+b,0)/x.length : null;
export function stdev(x) { if(x.length<2)return null; const m=mean(x);return Math.sqrt(x.reduce((s,v)=>s+(v-m)**2,0)/(x.length-1)); }
export function median(x) {const a=x.filter(Number.isFinite).sort((a,b)=>a-b);return a.length?(a[Math.floor(a.length/2)]+a[Math.floor((a.length-1)/2)])/2:null;}
export function shiftYears(date,n) {const d=new Date(isoTime(date)),y=d.getUTCFullYear()+n,m=d.getUTCMonth(),day=d.getUTCDate();const last=new Date(Date.UTC(y,m+1,0)).getUTCDate();return new Date(Date.UTC(y,m,Math.min(day,last))).toISOString().slice(0,10);}
export function monthNumber(date){return Number(date.slice(0,4))*12+Number(date.slice(5,7))-1;}
export function monthEnd(date){const d=new Date(isoTime(date));return new Date(Date.UTC(d.getUTCFullYear(),d.getUTCMonth()+1,0)).toISOString().slice(0,10);}

export function validateRows(rows){
  if(!rows.length)throw new Error('No hay observaciones para una de las selecciones.');
  if(new Set(rows.map(r=>r.currency)).size!==1||new Set(rows.map(r=>r.segment_id)).size!==1)
    throw new Error('Cada análisis requiere un solo tramo y moneda.');
  const keys=new Set();for(const r of rows){if(keys.has(r.observation_date))throw new Error('Fecha duplicada en una serie.');keys.add(r.observation_date);}
}

export function monthlyReturns(rows,end){
  const closes=new Map();
  for(const r of rows){const boundary=monthEnd(r.observation_date);if(boundary>end||days(r.observation_date,boundary)>3)continue;
    const key=r.observation_date.slice(0,7);if(!closes.has(key)||r.observation_date>closes.get(key).observation_date)closes.set(key,r);}
  const ordered=[...closes.values()].sort((a,b)=>a.observation_date.localeCompare(b.observation_date)),returns=[];
  for(let i=1;i<ordered.length;i++){const a=ordered[i-1],b=ordered[i];if(monthNumber(b.observation_date)-monthNumber(a.observation_date)!==1)continue;
    if(!(Number.isFinite(a.quota_value)&&a.quota_value>0&&Number.isFinite(b.quota_value)&&b.quota_value>0))continue;
    returns.push({month:b.observation_date.slice(0,7),date:b.observation_date,from:a.observation_date,value:b.quota_value/a.quota_value-1});}
  return returns;
}

export function analyze(input,{start,end}){
  const rows=input.filter(r=>r.observation_date>=start&&r.observation_date<=end).sort((a,b)=>a.observation_date.localeCompare(b.observation_date));
  validateRows(rows);
  const first=rows[0],last=rows.at(-1),elapsed=days(first.observation_date,last.observation_date);
  const valid=rows.every(r=>Number.isFinite(r.quota_value)&&r.quota_value>0);
  const monthly=monthlyReturns(rows,end),m=monthly.map(r=>r.value),sigma=stdev(m);
  const wealth=[],drawdowns=[];let peak=-Infinity,peakDate=null,worst=0,peakAtWorst=null,trough=null,peakValue=null;
  let flat=0,gaps=0;
  if(valid)for(let i=0;i<rows.length;i++){
    const r=rows[i];if(i){if(r.quota_value===rows[i-1].quota_value)flat++;if(days(rows[i-1].observation_date,r.observation_date)>7)gaps++;}
    if(r.quota_value>=peak){peak=r.quota_value;peakDate=r.observation_date;}
    const dd=r.quota_value/peak-1;
    if(dd<worst){worst=dd;peakAtWorst=peakDate;trough=r.observation_date;peakValue=peak;}
    wealth.push({date:r.observation_date,value:100*r.quota_value/first.quota_value});drawdowns.push({date:r.observation_date,value:dd});
  }
  const recovery=trough?rows.find(r=>r.observation_date>trough&&r.quota_value>=peakValue)?.observation_date??null:null;
  const rolling=[];for(let i=11;i<monthly.length;i++){
    const window=monthly.slice(i-11,i+1);if(monthNumber(window.at(-1).month+'-01')-monthNumber(window[0].month+'-01')===11)
      rolling.push({date:window.at(-1).date,value:stdev(window.map(x=>x.value))*Math.sqrt(12)});
  }
  const cumulative=valid&&elapsed>0?last.quota_value/first.quota_value-1:null;
  const annual=valid&&elapsed>=365?Math.expm1(Math.log(last.quota_value/first.quota_value)*365.25/elapsed):null;
  return {rows,first,last,elapsed,valid,wealth,drawdowns,monthly,rolling,cumulative,annual,
    volatility:valid&&m.length>=MIN_MONTHS?sigma*Math.sqrt(12):null,
    maxDrawdown:valid&&rows.length>=2?worst:null,peakDate:peakAtWorst,troughDate:trough,recoveryDate:recovery,
    drawdownDays:peakAtWorst?days(peakAtWorst,recovery??last.observation_date):0,
    bestMonth:m.length?Math.max(...m):null,worstMonth:m.length?Math.min(...m):null,
    positiveMonths:m.length?m.filter(v=>v>0).length/m.length:null,
    flatFraction:valid&&rows.length>1?flat/(rows.length-1):null,gaps,
    liquidityRatio:Number.isFinite(last.liquidity_total)&&Number.isFinite(last.portfolio_net)&&last.portfolio_net>0?last.liquidity_total/last.portfolio_net:null,
    qualityFlags:[...new Set(rows.flatMap(r=>r.quality_flags??[]))],
    monthlyCount:m.length,monthlyMean:mean(m),monthlyStd:sigma};
}

export function align(entries,start,end,mode='common'){
  if(!['common','individual'].includes(mode))throw new Error('Modo de alineación desconocido.');
  const candidates=entries.map(e=>({...e,rows:e.rows.filter(r=>r.observation_date>=start&&r.observation_date<=end)}));
  for(const e of candidates)validateRows(e.rows);
  let common=null;
  if(mode==='common')for(const e of candidates){const set=new Set(e.rows.map(r=>r.observation_date));common=common===null?set:new Set([...common].filter(d=>set.has(d)));}
  if(common&&common.size<2)throw new Error('No hay al menos dos fechas comunes. Cambia el periodo o elige historias individuales.');
  return candidates.map(e=>({...e,analysis:analyze(common?e.rows.filter(r=>common.has(r.observation_date)):e.rows,{start,end})}));
}

export function correlation(a,b){
  const index=new Map(b.map(r=>[r.month,r])),pairs=a.filter(r=>index.has(r.month)&&index.get(r.month).date===r.date&&index.get(r.month).from===r.from).map(r=>[r.value,index.get(r.month).value]);
  if(pairs.length<MIN_MONTHS)return {value:null,n:pairs.length};
  const x=pairs.map(v=>v[0]),y=pairs.map(v=>v[1]),mx=mean(x),my=mean(y),xx=x.reduce((s,v)=>s+(v-mx)**2,0),yy=y.reduce((s,v)=>s+(v-my)**2,0);
  const den=Math.sqrt(xx*yy);return {value:den>0?Math.max(-1,Math.min(1,x.reduce((s,v,i)=>s+(v-mx)*(y[i]-my),0)/den)):null,n:pairs.length};
}

export function calendarYears(monthly){
  const years=new Map();for(const r of monthly){const y=r.month.slice(0,4);if(!years.has(y))years.set(y,[]);years.get(y).push(r);}
  return [...years].map(([year,rows])=>({year,months:rows.length,value:rows.length===12?rows.reduce((a,r)=>a*(1+r.value),1)-1:null}));
}
