import test from 'node:test';
import assert from 'node:assert/strict';
import {analyze,align,monthlyReturns,stdev,correlation,shiftYears,calendarYears} from '../site/dashboard/analytics.mjs';
const row=(date,value,extra={})=>({observation_date:date,quota_value:value,series_id:'A',segment_id:'A-R001',currency:'BOB',liquidity_total:5,portfolio_net:100,quality_flags:[],...extra});
const options={start:'2020-01-01',end:'2026-12-31'};
test('Variación y caída se calculan desde las cuotas, con recuperación real',()=>{
 const a=analyze([row('2024-01-01',100),row('2024-01-02',120),row('2024-01-03',90),row('2024-01-04',120)],options);
 assert.ok(Math.abs(a.cumulative-.2)<1e-12);assert.equal(a.maxDrawdown,-.25);assert.equal(a.peakDate,'2024-01-02');assert.equal(a.troughDate,'2024-01-03');assert.equal(a.recoveryDate,'2024-01-04');assert.equal(a.drawdownDays,2);assert.equal(a.annual,null);assert.equal(a.liquidityRatio,.05);
});
test('No se anualiza una historia menor de 365 días',()=>{assert.equal(analyze([row('2024-01-01',100),row('2024-12-29',105)],options).annual,null);});
test('CAGR usa días efectivos y no la tasa reportada por ASFI',()=>{const a=analyze([row('2023-01-01',100,{reported_rate_30d_pct:99}),row('2024-01-01',110)],options);assert.ok(Math.abs(a.annual-((1.1)**(365.25/365)-1))<1e-12);});
test('Nulos y cuota cero no se omiten para fabricar una trayectoria',()=>{for(const value of [0,null,-1]){const a=analyze([row('2024-01-01',100),row('2024-01-02',value),row('2024-01-03',110)],options);assert.equal(a.cumulative,null);assert.equal(a.volatility,null);assert.equal(a.maxDrawdown,null);}});
test('Cierres mensuales rechazan mes incompleto, hueco y cierre antiguo',()=>{const r=[row('2024-01-31',100),row('2024-02-29',110),row('2024-04-30',121),row('2024-05-25',123),row('2024-06-28',124)];const m=monthlyReturns(r,'2024-06-28');assert.equal(m.length,1);assert.equal(m[0].month,'2024-02');assert.ok(Math.abs(m[0].value-.1)<1e-12);});
test('Volatilidad requiere 12 retornos y usa desviación muestral por raíz de 12',()=>{
 const r=[];let value=100;for(let i=0;i<14;i++){const d=new Date(Date.UTC(2023,i+1,0)).toISOString().slice(0,10);if(i)value*=1+(i%2?.01:-.005);r.push(row(d,value));}
 const a=analyze(r,options);assert.equal(a.monthly.length,13);assert.ok(Math.abs(a.volatility-stdev(a.monthly.map(x=>x.value))*Math.sqrt(12))<1e-12);assert.equal(analyze(r.slice(0,12),options).volatility,null);assert.equal(a.rolling.length,2);
});
test('Fechas comunes son intersección exacta; no hay relleno',()=>{const r=align([{rows:[row('2024-01-01',100),row('2024-01-02',105),row('2024-01-03',110)]},{rows:[row('2024-01-01',100),row('2024-01-03',120)]}],options.start,options.end);assert.equal(r[0].analysis.rows.length,2);assert.equal(r[1].analysis.rows.length,2);assert.equal(r[0].analysis.first.observation_date,'2024-01-01');assert.throws(()=>align([{rows:[row('2024-01-01',1)]},{rows:[row('2024-01-02',2)]}],options.start,options.end));});
test('Se rechaza mezcla de monedas, tramos y fechas duplicadas',()=>{assert.throws(()=>analyze([row('2024-01-01',100),row('2024-01-02',101,{currency:'USD'})],options));assert.throws(()=>analyze([row('2024-01-01',100),row('2024-01-02',101,{segment_id:'A-R002'})],options));assert.throws(()=>analyze([row('2024-01-01',100),row('2024-01-01',101)],options));});
test('Correlación usa pares de intervalos idénticos, con mínimo y varianza positiva',()=>{const a=Array.from({length:12},(_,i)=>({month:'2024-'+String(i+1).padStart(2,'0'),date:'fin-'+i,from:'inicio-'+i,value:i*.01}));assert.ok(Math.abs(correlation(a,a).value-1)<1e-12);assert.equal(correlation(a.slice(1),a).value,null);assert.equal(correlation(a,a.map(x=>({...x,date:x.date+'x'}))).value,null);assert.equal(correlation(a,a.map(x=>({...x,value:0}))).value,null);});
test('Año calendario requiere 12 meses y se compone geométricamente',()=>{const m=Array.from({length:12},(_,i)=>({month:'2024-'+String(i+1).padStart(2,'0'),value:.01}));assert.ok(Math.abs(calendarYears(m)[0].value-(1.01**12-1))<1e-12);assert.equal(calendarYears(m.slice(1))[0].value,null);});
test('Presets respetan años bisiestos y liquidez negativa permanece negativa',()=>{assert.equal(shiftYears('2024-02-29',-1),'2023-02-28');assert.equal(analyze([row('2024-01-01',100,{liquidity_total:-5})],options).liquidityRatio,-.05);});
