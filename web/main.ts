import "zone.js";
import "@angular/compiler";
import { Component } from "@angular/core";
import { bootstrapApplication } from "@angular/platform-browser";
import { init, use } from "echarts/core";
import { BarChart, LineChart } from "echarts/charts";
import { TooltipComponent, GridComponent } from "echarts/components";
import { CanvasRenderer } from "echarts/renderers";
use([BarChart, LineChart, TooltipComponent, GridComponent, CanvasRenderer]);

class Retail {
  suggestions = [
    "Türkiye’deki outlet mağazalarının son 12 haftalık kapasite değişimini ülke ve kategori bazında karşılaştır",
    "Son 8 hafta satış",
    "Mağaza bazında son 4 haftalık stok",
    "Son 6 hafta kategori bazında satış",
  ];
  question = this.suggestions[0];
  history: string[] = [];
  submitted = "";
  result: any = null;
  busy = false;
  message = "";
  chart: any;
  ngAfterViewInit() {
    try {
      this.history = JSON.parse(localStorage.getItem("history") || "[]");
    } catch {}
    this.chart = init(document.getElementById("chart")!);
    new ResizeObserver(() => this.chart.resize()).observe(
      document.getElementById("chart")!,
    );
    setTimeout(() => this.submit(), 0);
  }
  async submit(excel = false) {
    if (this.busy) return;
    const question = excel ? this.submitted : this.question.trim();
    if (!question) return;
    this.busy = true;
    this.message = "";
    if (!excel) {
      this.chart.clear();
      this.result = null;
    }
    try {
      const response = await fetch("/api/" + (excel ? "excel" : "report"), {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ question }),
      });
      if (!response.ok) {
        const reason = await response.json().catch(() => null);
        throw new Error(
          typeof reason?.detail === "string"
            ? reason.detail
            : "Rapor hazırlanamadı. Girdiyi kontrol et.",
        );
      }
      if (excel) {
        const a = document.createElement("a");
        a.href = URL.createObjectURL(await response.blob());
        a.download = "mercek.xlsx";
        a.click();
        setTimeout(() => URL.revokeObjectURL(a.href), 1000);
        return;
      }
      const r = await response.json();
      this.submitted = question;
      this.result = r;
      this.history = [
        question,
        ...this.history.filter((v) => v !== question),
      ].slice(0, 8);
      try {
        localStorage.setItem("history", JSON.stringify(this.history));
      } catch {}
      const values = r.rows.map((row) => row[row.length - 1]);
      this.chart.setOption(
        {
          grid: { top: 28, left: 60, right: 35, bottom: 50 },
          tooltip: { trigger: "axis", renderMode: "richText" },
          xAxis: {
            type: "category",
            data: r.rows.map((row) => row[0]),
            axisLabel: { hideOverlap: true },
          },
          yAxis: {
            type: "value",
            splitLine: { lineStyle: { color: "#ece9e3" } },
          },
          series: [
            {
              name: r.columns[r.columns.length - 1],
              type: r.chart,
              barMaxWidth: 66,
              data: values.map((value) => ({
                value,
                itemStyle: { color: value < 0 ? "#cd4d32" : "#087864" },
              })),
              lineStyle: { color: "#087864", width: 3 },
              label: {
                show: values.length < 12,
                position: "top",
                fontWeight: 650,
              },
            },
          ],
        },
        true,
      );
      requestAnimationFrame(() => this.chart.resize());
    } catch (e) {
      this.message = e instanceof Error ? e.message : "Bağlantıyı kontrol et.";
    } finally {
      this.busy = false;
    }
  }
}
Component({
  standalone: true,
  selector: "retail-app",
  template: `
  <header><strong>◉ Mercek</strong><small>Perakende analizi · Sentetik veri</small></header>
  <main><h1>Mağaza performansı</h1>
  <p>Satış, stok veya kapasiteyi mağaza, kategori, ülke ya da hafta bazında incele.</p>
  <form (submit)="$event.preventDefault();submit()">
    <textarea #q [value]="question" (input)="question=q.value" aria-label="Analiz sorusu" maxlength="400" rows="2"></textarea>
    <button class="run" [disabled]="busy">Analiz et ↗</button>
  </form>
  <div class="examples">
  @for(s of suggestions;track s){<button (click)="question=s;submit()" [disabled]="busy">{{$index===0?'Outlet kapasitesi':s}}</button>}
  </div>
  <div role="status">{{busy?"İşleniyor…":message}}</div>
  <div class="report" [class.empty]="!result">
  @if(result){
    <div class="row"><div><small>{{result.scope}}</small><h2>{{result.metric}} · {{result.columns.at(-1)}}</h2></div>
    <button (click)="submit(true)" [disabled]="busy">Excel indir ↓</button></div>
    <p>{{result.description}}</p>
  }
  <div class="split">
  <div id="chart"></div>
  @if(result){<div class="table"><table><thead><tr>@for(h of result.columns;track h){<th>{{h}}</th>}</tr></thead>
  <tbody>@for(row of result.rows;track $index){<tr>@for(val of row;track $index){<td>{{val}}</td>}</tr>}</tbody></table></div>}
  </div>
  @if(result){
  <details><summary>SQL ve parametreler · {{result.backend}} · {{result.planner}} · {{result.ms}} ms</summary>
  <p>{{submitted}}</p>
  <p>Mağaza anahtarıyla haftalık ölçümler birleştirilir. Seçilen dönem ve yetki filtresinden sonra gruplar toplanır. Fark, son hafta eksi ilk haftadır.</p>
  <pre>{{result.sql}}</pre><p>Parametreler · {{result.params.join(" / ")}}</p></details>}
  </div>
  <details><summary>Bu tarayıcıdaki sorgular</summary>
  @for(s of history;track s){<button [disabled]="busy" (click)="question=s;submit()">{{s}}</button>}
  </details></main>`,
})(Retail);
bootstrapApplication(Retail);
