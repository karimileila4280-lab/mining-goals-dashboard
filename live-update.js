(() => {
  const status = document.getElementById("live-status");
  if (!status) return;
  const labels = new Map([
    ["دلار آزاد","دلار آزاد"],["طلای ۱۸ عیار","طلای ۱۸ عیار"],
    ["سکه امامی","سکه امامی"],["اونس طلا","اونس طلا"],["شاخص کل","شاخص کل"],
    ["نفت برنت","نفت برنت"],["نقره جهانی","نقره جهانی"],
    ["مس لندن · TGJU","مس · LME"],["مس COMEX · Yahoo","مس · COMEX"]
  ]);
  const cards = new Map([...document.querySelectorAll("#sec-cards .kc")]
    .map(card => [card.querySelector("b").textContent.trim(),card]));
  const time = new Intl.DateTimeFormat("fa-IR",{timeZone:"Asia/Tehran",dateStyle:"short",timeStyle:"short"});
  const symbol = text => text.replaceAll("ي","ی").replaceAll("ك","ک").trim();
  const values = new Map();
  const approx = new Intl.NumberFormat("fa-IR",{maximumFractionDigits:2});
  status.hidden = false;

  async function refreshSteel() {
    const panel = document.getElementById("live-steel");
    if (!panel) return;
    let sources;
    try {
      const response = await fetch("/api/steel", {cache:"no-store"});
      if (!response.ok) throw Error("steel unavailable");
      sources = await response.json();
    } catch {
      return;
    }
    const table = document.createElement("table");
    const head = table.createTHead().insertRow();
    for (const label of ["محصول / سایز","قیمت","واحد","تاریخ منبع"]) head.insertCell().textContent=label;
    const body = table.createTBody();
    for (const [key,label] of [["rebar","میلگرد"],["beam","تیرآهن"]]) {
      const source = sources[key];
      for (const item of (source?.data ?? []).slice(0,6)) {
        const row=body.insertRow();
        for (const val of [label+" "+item.size,approx.format(item.price),item.unit,item.reported || "—"]) row.insertCell().textContent=val;
      }
    }
    const title = document.createElement("p");
    const failed = ["rebar","beam"].filter(key=>!sources[key]?.data || sources[key].error);
    title.textContent = "آهن آنلاین · آخرین نرخ‌های منتشرشده" +
      (failed.length ? " · دریافت تازه "+failed.map(key=>key==="rebar"?"میلگرد":"تیرآهن").join(" و ")+" ناموفق بود" : "");
    const scroll = document.createElement("div");
    scroll.className="scroll";
    scroll.append(table);
    panel.replaceChildren(title,scroll);
    panel.hidden=false;
  }
  function render(sources) {
    let count = 0;
    for (const [key, provider] of [["tgju","TGJU"],["index","TSETMC"],["copper","Yahoo Finance"]]) {
      const source = sources[key];
      for (const [name, item] of Object.entries(source?.data ?? {})) {
        const card = cards.get(labels.get(name));
        if (!card || !Number.isFinite(item.price)) continue;
        const samples = values.get(name) ?? (item.series ?? []).slice(-19);
        if (samples.at(-1) !== item.price) samples.push(item.price);
        if (samples.length > 20) samples.shift();
        values.set(name,samples);
        card.querySelector(".v").textContent = key === "copper" ? item.price.toFixed(4) : approx.format(item.price);
        const stamp = item.reported ? " · ثبت منبع: " + (key==="copper" ? time.format(new Date(item.reported)) : item.reported) : "";
        card.querySelector("em").textContent = item.unit + " · " + provider + stamp +
          " · دریافت: " + time.format(new Date(source.fetched)) + (source.error ? " · دریافت تازه ناموفق" : "");
        const delta = item.price - samples[0];
        card.classList.toggle("up",delta>0);
        card.classList.toggle("down",delta<0);
        card.classList.toggle("flat",delta===0);
        if (samples.length >= 2) {
          const ns="http://www.w3.org/2000/svg", svg=document.createElementNS(ns,"svg");
          svg.setAttribute("viewBox","0 0 100 22");
          svg.setAttribute("aria-label", key==="copper" ? "نمونه‌های قیمت یاهو" : "روند قیمت در این بازدید");
          const low=Math.min(...samples), span=Math.max(...samples)-low || 1;
          for (let i=1;i<samples.length;i++) {
            const edge=document.createElementNS(ns,"line");
            edge.setAttribute("x1",(i-1)*100/(samples.length-1));
            edge.setAttribute("x2",i*100/(samples.length-1));
            edge.setAttribute("y1",20-18*(samples[i-1]-low)/span);
            edge.setAttribute("y2",20-18*(samples[i]-low)/span);
            edge.setAttribute("stroke",samples[i]>samples[i-1]?"var(--up)":samples[i]<samples[i-1]?"var(--down)":"var(--ink3)");
            edge.setAttribute("stroke-width","1.9");
            svg.append(edge);
          }
          card.querySelector("svg")?.remove();
          card.append(svg);
        }
        if (!source.error) count++;
      }
    }
    const stocks = sources.stocks;
    if (stocks?.data) {
      for (const row of document.querySelectorAll("[data-stock-panel] tbody tr")) {
        if (row.cells.length !== 5) continue;
        const quote = stocks.data[symbol(row.cells[0].querySelector("b")?.textContent ?? "")];
        if (!quote) continue;
        row.cells[2].textContent = approx.format(quote.price);
        row.cells[3].textContent = quote.change == null ? "—" : approx.format(quote.change) + "٪";
        row.cells[4].textContent = time.format(new Date(stocks.fetched)) + (stocks.error ? " · دریافت تازه ناموفق" : "");
      }
    }
    status.textContent = count ? `${approx.format(count)} نرخ از منابع بازار دریافت شد. زمان هر نرخ روی کارت دیده می‌شود.` :
      "دریافت تازه از منابع قیمت موفق نشد. آخرین مقادیر ثبت‌شده باقی مانده‌اند.";
  }
  let pending = false;
  async function refresh() {
    if (pending) return;
    pending = true;
    try {
      const response = await fetch("/api/prices",{cache:"no-store"});
      if (!response.ok) throw Error("market unavailable");
      render(await response.json());
    } catch {
      status.textContent = "اتصال به سرویس قیمت برقرار نشد. آخرین داده ثبت‌شده نمایش داده می‌شود.";
    } finally {
      pending = false;
    }
  }
  status.textContent = "در حال دریافت قیمت‌ها…";
  refresh();
  refreshSteel();
  setInterval(() => { if (!document.hidden) refreshSteel(); },30000);
  setInterval(() => { if (!document.hidden) refresh(); },15000);
  document.addEventListener("visibilitychange",() => { if (!document.hidden) refresh(); });
})();
