export const PALETTE=['#1f63b5','#b0306a','#a87c00','#00876b','#c0582a','#5546c9'];
export const escape=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const number=(v,p=2)=>Number.isFinite(v)?v.toLocaleString('es-BO',{maximumFractionDigits:p,minimumFractionDigits:p}):'—';
const stamp=s=>s?new Date(s+'T00:00:00Z').toLocaleDateString('es-BO',{day:'2-digit',month:'short',year:'numeric',timeZone:'UTC'}):'—';
const fmt=(v,percent)=>percent?number(v*100)+' %':number(v);
const time=d=>Date.parse(d+'T00:00:00Z');
const scaffold=(body,w,h,label)=>`<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${w} ${h}" role="img" aria-label="${escape(label)}" style="width:100%;height:auto;font-family:Schibsted Grotesk,Segoe UI,Arial,sans-serif"><rect width="${w}" height="${h}" fill="white"/>${body}</svg>`;
const empty=(el,message)=>{el.innerHTML=`<div class="chart-empty">${escape(message)}</div>`;};
function bounds(values,zero=false){let lo=Math.min(...values),hi=Math.max(...values);if(zero){lo=Math.min(0,lo);hi=Math.max(0,hi);}const pad=Math.max((hi-lo)*.1,Math.abs(hi)*.005,1e-8);return[lo-pad,hi+pad];}
function tooltip(el,event,content){let tip=el.querySelector('.plot-tooltip');if(!tip){tip=document.createElement('div');tip.className='plot-tooltip';el.append(tip);}tip.innerHTML=content;tip.hidden=false;const box=el.getBoundingClientRect();tip.style.left=Math.min(Math.max(8,event.clientX-box.left+14),Math.max(8,box.width-240))+'px';tip.style.top=Math.max(4,event.clientY-box.top-75)+'px';}

export function line(el,lines,{percent=false,label='Evolución',area=false,baseline=null,gapDays=7}={}){
  const valid=lines.filter(l=>l.points?.some(p=>Number.isFinite(p.value)));
  if(!valid.length)return empty(el,'No hay observaciones suficientes para este gráfico.');
  const all=valid.flatMap(l=>l.points.filter(p=>Number.isFinite(p.value))),w=800,h=300,L=66,R=22,T=22,B=38;
  const xlo=Math.min(...all.map(p=>time(p.date))),xhi=Math.max(...all.map(p=>time(p.date)));
  let [ylo,yhi]=bounds(all.map(p=>p.value).concat(baseline===null?[]:[baseline]));
  if(area&&baseline===0){yhi=0;ylo=Math.min(ylo,-.0001);}
  const x=v=>L+(v-xlo)/(xhi-xlo||1)*(w-L-R),y=v=>T+(yhi-v)/(yhi-ylo)*(h-T-B);
  let s='';for(let i=0;i<5;i++){const v=ylo+(yhi-ylo)*i/4,yy=y(v);s+=`<line x1="${L}" y1="${yy}" x2="${w-R}" y2="${yy}" stroke="#E8EDF2"/><text x="${L-10}" y="${yy+4}" text-anchor="end" fill="#718096" font-size="11">${escape(fmt(v,percent))}</text>`;}
  for(let i=0;i<4;i++){const v=xlo+(xhi-xlo)*i/3,xx=x(v),d=new Date(v).toISOString().slice(0,10);s+=`<text x="${xx}" y="${h-10}" text-anchor="${i===0?'start':i===3?'end':'middle'}" fill="#718096" font-size="11">${escape(stamp(d))}</text>`;}
  if(baseline!==null)s+=`<line x1="${L}" y1="${y(baseline)}" x2="${w-R}" y2="${y(baseline)}" stroke="#9CA9B7" stroke-dasharray="4 5"/>`;
  for(const l of valid){const pts=l.points.filter(p=>Number.isFinite(p.value));let segments=[],segment=[];
    for(const p of pts){if(segment.length&&(time(p.date)-time(segment.at(-1).date))/86400000>gapDays){segments.push(segment);segment=[];}segment.push(p);}if(segment.length)segments.push(segment);
    for(const a of segments){const path=a.map((p,i)=>(i?'L':'M')+x(time(p.date)).toFixed(2)+','+y(p.value).toFixed(2)).join(' ');
      if(area&&a.length>1){const base=Math.max(ylo,Math.min(yhi,baseline??0));s+=`<path d="${path} L${x(time(a.at(-1).date))},${y(base)} L${x(time(a[0].date))},${y(base)} Z" fill="${l.color}" fill-opacity="0.07"/>`;}
      s+=`<path d="${path}" fill="none" stroke="${l.color}" stroke-width="2.6" stroke-linejoin="round" stroke-linecap="round"/>`;if(a.length===1)s+=`<circle cx="${x(time(a[0].date))}" cy="${y(a[0].value)}" r="2.5" fill="${l.color}"/>`;
    }
  }
  s+=`<line class="crosshair" x1="0" x2="0" y1="${T}" y2="${h-B}" stroke="#718096" stroke-dasharray="3 4" visibility="hidden"/>`;
  el.innerHTML=scaffold(s,w,h,label);const svg=el.querySelector('svg'),cross=el.querySelector('.crosshair');
  const reference=valid[0].points;
  svg.addEventListener('pointermove',event=>{const rect=svg.getBoundingClientRect(),xx=(event.clientX-rect.left)/rect.width*w,t=xlo+(xx-L)/(w-L-R)*(xhi-xlo);
    let lo=0,hi=reference.length-1;while(lo<hi){const mid=Math.floor((lo+hi)/2);if(time(reference[mid].date)<t)lo=mid+1;else hi=mid;}if(lo>0&&Math.abs(time(reference[lo-1].date)-t)<Math.abs(time(reference[lo].date)-t))lo--;
    const d=reference[lo].date;cross.setAttribute('x1',x(time(d)));cross.setAttribute('x2',x(time(d)));cross.setAttribute('visibility','visible');
    tooltip(el,event,`<strong>${escape(stamp(d))}</strong>`+valid.map(l=>{const p=l.points.find(p=>p.date===d);return `<div><i style="background:${l.color}"></i>${escape(l.label)}<b>${p?escape(fmt(p.value,percent)):'Sin dato'}</b></div>`;}).join(''));
  });svg.addEventListener('pointerleave',()=>{cross.setAttribute('visibility','hidden');const tip=el.querySelector('.plot-tooltip');if(tip)tip.hidden=true;});
}

export function scatter(el,entries,{annual=true}={}){
  const points=entries.map(e=>({label:e.label,color:e.color,x:e.analysis.volatility,y:annual?e.analysis.annual:e.analysis.cumulative})).filter(p=>Number.isFinite(p.x)&&Number.isFinite(p.y));
  if(!points.length)return empty(el,'La dispersión requiere al menos 12 retornos mensuales válidos por serie.');
  const w=430,h=300,L=62,R=36,T=25,B=54,xlo=0,xhi=Math.max(...points.map(p=>p.x),.000001)*1.2,[ylo,yhi]=bounds(points.map(p=>p.y),true),x=v=>L+(v-xlo)/(xhi-xlo)*(w-L-R),y=v=>T+(yhi-v)/(yhi-ylo)*(h-T-B);
  let s='';for(let i=0;i<4;i++){const v=ylo+(yhi-ylo)*i/3;s+=`<line x1="${L}" x2="${w-R}" y1="${y(v)}" y2="${y(v)}" stroke="#E8EDF2"/><text x="${L-8}" y="${y(v)+4}" font-size="10" fill="#718096" text-anchor="end">${escape(fmt(v,true))}</text>`;const xx=xlo+(xhi-xlo)*i/3;s+=`<text x="${x(xx)}" y="${h-B+19}" text-anchor="middle" font-size="10" fill="#718096">${escape(fmt(xx,true))}</text>`;}
  points.forEach((p,i)=>{s+=`<circle data-point="${i}" cx="${x(p.x)}" cy="${y(p.y)}" r="7" fill="${p.color}" stroke="white" stroke-width="2" tabindex="0"><title>${escape(p.label)} · Volatilidad ${fmt(p.x,true)} · Variación ${fmt(p.y,true)}</title></circle><text x="${x(p.x)+10}" y="${y(p.y)-9}" fill="${p.color}" font-size="11" font-weight="700">${escape(p.label)}</text>`;});
  s+=`<text x="${(L+w-R)/2}" y="${h-8}" text-anchor="middle" font-size="11" fill="#526273">Volatilidad anualizada observada</text>`;
  el.innerHTML=scaffold(s,w,h,'Variación de cuota y volatilidad');
  el.querySelectorAll('[data-point]').forEach(node=>{node.addEventListener('pointermove',event=>{const p=points[Number(node.dataset.point)];tooltip(el,event,`<strong>${escape(p.label)}</strong><div>Variación ${annual?'anualizada':'acumulada'}<b>${fmt(p.y,true)}</b></div><div>Volatilidad<b>${fmt(p.x,true)}</b></div>`);});node.addEventListener('pointerleave',()=>{const tip=el.querySelector('.plot-tooltip');if(tip)tip.hidden=true;});});
}

export function heatmap(el,monthly){
  if(!monthly.length)return empty(el,'No hay intervalos mensuales completos en el periodo seleccionado.');
  const years=[...new Set(monthly.map(r=>r.month.slice(0,4)))].sort().reverse(),index=new Map(monthly.map(r=>[r.month,r])),max=Math.max(...monthly.map(r=>Math.abs(r.value)),.001);
  let html='<table class="heatmap"><caption class="sr-only">Variación mensual de la cuota, meses calendario completos</caption><thead><tr><th>Año</th>'+['E','F','M','A','M','J','J','A','S','O','N','D'].map(v=>`<th>${v}</th>`).join('')+'<th>Año completo</th></tr></thead><tbody>';
  for(const year of years){html+=`<tr><th>${year}</th>`;let complete=true,growth=1;
    for(let month=1;month<=12;month++){const p=index.get(year+'-'+String(month).padStart(2,'0'));if(!p){complete=false;html+='<td class="missing" title="Sin intervalo mensual completo">—</td>';continue;}
      growth*=1+p.value;const alpha=.09+.4*Math.sqrt(Math.abs(p.value)/max),bg=p.value<0?`rgba(193,18,31,${alpha})`:`rgba(31,99,181,${alpha})`;
      html+=`<td style="background:${bg};color:${alpha>.37?'white':'#14284B'}" title="${escape(p.month)}: ${escape(fmt(p.value,true))}; ${p.from} a ${p.date}">${escape(number(p.value*100))}</td>`;
    }html+=`<td class="year-total" title="Solo se calcula con 12 meses">${complete?escape(fmt(growth-1,true)):'—'}</td></tr>`;
  }el.innerHTML=html+'</tbody></table>';
}

export function bars(el,items,{label='',percent=false}={}){
  if(!items.length)return empty(el,'No hay datos para este alcance.');const max=Math.max(...items.map(x=>Math.abs(x.value)),1e-9);
  el.innerHTML=`<div class="bar-list" aria-label="${escape(label)}">`+items.map((p,i)=>`<div class="bar-item"><div><span>${escape(p.label)}</span><b>${escape(percent?fmt(p.value,true):number(p.value,p.value>1000?0:2))}</b></div><div class="bar-track"><i style="width:${Math.max(.3,Math.abs(p.value)/max*100)}%;background:${p.color??PALETTE[i%PALETTE.length]}"></i></div></div>`).join('')+'</div>';
}

export function histogram(el,monthly,color=PALETTE[0]){
  const values=monthly.map(p=>p.value);if(values.length<2)return empty(el,'Se necesitan al menos dos retornos mensuales.');
  let lo=Math.min(...values),hi=Math.max(...values);if(lo===hi){lo-=.0001;hi+=.0001;}
  const n=Math.min(12,Math.max(4,Math.ceil(Math.sqrt(values.length)))),width=(hi-lo)/n,bins=Array(n).fill(0);
  values.forEach(v=>bins[Math.min(n-1,Math.floor((v-lo)/width))]++);
  const w=700,h=265,L=45,R=20,T=22,B=40,max=Math.max(...bins);let svg='';
  for(let i=0;i<=4;i++){const v=max*i/4,yy=h-B-(h-B-T)*v/max;svg+=`<line x1="${L}" x2="${w-R}" y1="${yy}" y2="${yy}" stroke="#E8EDF2"/><text x="${L-10}" y="${yy+4}" text-anchor="end" font-size="11" fill="#718096">${number(v,0)}</text>`;}
  bins.forEach((count,i)=>{const x=L+i*(w-L-R)/n,bh=(h-B-T)*count/max;svg+=`<rect x="${x+2}" y="${h-B-bh}" width="${(w-L-R)/n-4}" height="${bh}" rx="3" fill="${color}" fill-opacity=".8"><title>${escape(fmt(lo+i*width,true))} a ${escape(fmt(lo+(i+1)*width,true))}: ${count} meses</title></rect>`;});
  [0,.5,1].forEach(f=>{svg+=`<text x="${L+(w-L-R)*f}" y="${h-12}" text-anchor="${f===0?'start':f===1?'end':'middle'}" font-size="11" fill="#718096">${escape(fmt(lo+(hi-lo)*f,true))}</text>`;});el.innerHTML=scaffold(svg,w,h,'Distribución de variaciones mensuales');
}

export function downloadSVG(el,name){const svg=el.querySelector('svg');if(!svg)return;const url=URL.createObjectURL(new Blob([new XMLSerializer().serializeToString(svg)],{type:'image/svg+xml;charset=utf-8'}));const link=document.createElement('a');link.href=url;link.download=name+'.svg';link.click();setTimeout(()=>URL.revokeObjectURL(url),1000);}
