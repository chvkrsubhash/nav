(() => {
  let selectedScheme = null;
  let selectedRef = null;
  let activeDur = "5Y";
  let txRows = [];
  let sortKey = "installment";
  let sortAsc = true;
  let page = 1;
  const PAGE_SIZE = 25;

  const errBox = document.getElementById("sipError");
  const resBox = document.getElementById("sipResults");

  attachFundSearch(document.getElementById("sipSchemeInput"), document.getElementById("sipSchemeResults"), (item) => {
    selectedScheme = item;
    document.getElementById("sipSchemeInput").value = item.scheme_name;
    document.getElementById("sipSchemeLabel").textContent = `${item.scheme_name} (${item.scheme_code})`;
  });

  attachFundSearch(document.getElementById("sipRefInput"), document.getElementById("sipRefResults"), (item) => {
    selectedRef = item;
    document.getElementById("sipRefInput").value = item.scheme_name;
    document.getElementById("sipRefLabel").textContent = `${item.scheme_name} (${item.scheme_code})`;
  });

  document.querySelectorAll("#sipDurBtns button").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll("#sipDurBtns button").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      activeDur = btn.dataset.dur;
      document.getElementById("sipStartDate").value = "";
      document.getElementById("sipEndDate").value = "";
    });
  });

  function payloadFromInputs() {
    return {
      scheme_code: selectedScheme ? selectedScheme.scheme_code : null,
      reference_code: selectedRef ? selectedRef.scheme_code : null,
      monthly_amount: Number(document.getElementById("sipAmount").value || 5000),
      investment_day: Number(document.getElementById("sipDay").value || 1),
      step_up_pct: Number(document.getElementById("sipStepUp").value || 0),
      duration: activeDur,
      start_date: document.getElementById("sipStartDate").value || null,
      end_date: document.getElementById("sipEndDate").value || null,
      valuation_date: document.getElementById("sipValDate").value || null
    };
  }

  function renderTable() {
    const sorted = [...txRows].sort((a, b) => {
      const va = a[sortKey], vb = b[sortKey];
      if (va === vb) return 0;
      const cmp = va > vb ? 1 : -1;
      return sortAsc ? cmp : -cmp;
    });
    const totalPages = Math.max(1, Math.ceil(sorted.length / PAGE_SIZE));
    page = Math.min(page, totalPages);
    const slice = sorted.slice((page - 1) * PAGE_SIZE, page * PAGE_SIZE);

    const tbody = document.getElementById("sipTxBody");
    tbody.innerHTML = "";
    slice.forEach((tx) => {
      const tr = document.createElement("tr");
      const glCls = returnColorClass(tx.unrealized_gain);
      tr.innerHTML = `
        <td>${tx.installment}</td>
        <td>${tx.scheduled_date}</td>
        <td>${tx.transaction_date}</td>
        <td class="text-end">${fmtINR(tx.amount, 0)}</td>
        <td class="text-end">${fmtNum(tx.nav, 4)}</td>
        <td class="text-end">${fmtNum(tx.units, 4)}</td>
        <td class="text-end">${fmtNum(tx.cumulative_units, 4)}</td>
        <td class="text-end">${fmtINR(tx.cumulative_invested, 0)}</td>
        <td class="text-end fw-semibold">${fmtINR(tx.investment_value, 2)}</td>
        <td class="text-end ${glCls}">${fmtINR(tx.unrealized_gain, 2)}</td>
      `;
      tbody.appendChild(tr);
    });
    document.getElementById("sipPageInfo").textContent = `Page ${page} of ${totalPages} (${sorted.length} installments)`;
  }

  document.querySelectorAll("#sipTxTable th.sortable").forEach((th) => {
    th.addEventListener("click", () => {
      const k = th.dataset.key;
      if (sortKey === k) sortAsc = !sortAsc;
      else { sortKey = k; sortAsc = true; }
      renderTable();
    });
  });

  document.getElementById("sipPrevBtn").addEventListener("click", () => { if (page > 1) { page--; renderTable(); } });
  document.getElementById("sipNextBtn").addEventListener("click", () => {
    if (page < Math.ceil(txRows.length / PAGE_SIZE)) { page++; renderTable(); }
  });

  document.getElementById("sipRunBtn").addEventListener("click", async () => {
    errBox.classList.add("d-none");
    if (!selectedScheme) {
      errBox.textContent = "Please search and select a mutual fund scheme.";
      errBox.classList.remove("d-none");
      return;
    }

    const resp = await fetch("/api/sip-analysis", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payloadFromInputs())
    });
    const data = await resp.json();
    if (!resp.ok || data.error) {
      errBox.textContent = data.error || "SIP analysis failed.";
      errBox.classList.remove("d-none");
      resBox.classList.add("d-none");
      return;
    }

    resBox.classList.remove("d-none");
    const s = data.summary;
    document.getElementById("sipAdjNotice").classList.toggle("d-none", !s.has_adjustments);

    document.getElementById("skAmt").textContent = fmtINR(s.monthly_amount, 0);
    document.getElementById("skCount").textContent = s.installments;
    document.getElementById("skInv").textContent = fmtINR(s.total_invested, 0);
    document.getElementById("skUnits").textContent = fmtNum(s.total_units, 4);
    document.getElementById("skAvgNav").textContent = "₹" + fmtNum(s.avg_acquisition_nav, 4);
    document.getElementById("skValNav").textContent = "₹" + fmtNum(s.latest_nav, 4);
    document.getElementById("skFinal").textContent = fmtINR(s.final_value, 2);

    const gEl = document.getElementById("skGain");
    gEl.textContent = fmtINR(s.absolute_gain, 2);
    gEl.className = `kpi-value ${returnColorClass(s.absolute_gain)}`;

    const rEl = document.getElementById("skTotRet");
    rEl.textContent = fmtPct(s.total_return_pct, true);
    rEl.className = `kpi-value ${returnColorClass(s.total_return_pct)}`;

    const xEl = document.getElementById("skXirr");
    xEl.textContent = s.xirr !== null ? fmtPct(s.xirr, true) : "N/A";
    xEl.className = `kpi-value ${returnColorClass(s.xirr)}`;

    document.getElementById("skBest").textContent = fmtPct(s.best_outcome.return_pct, true);
    document.getElementById("skBestSub").textContent = `${s.best_outcome.transaction_date} (NAV ₹${s.best_outcome.nav})`;
    document.getElementById("skWorst").textContent = fmtPct(s.worst_outcome.return_pct, true);
    document.getElementById("skWorstSub").textContent = `${s.worst_outcome.transaction_date} (NAV ₹${s.worst_outcome.nav})`;
    document.getElementById("skContribDur").textContent = `${s.contribution_years} yrs`;
    document.getElementById("skInvDur").textContent = `${s.investment_years} yrs`;

    const c = data.charts;
    ecLineChart("sipValChart", [
      { name: "Total Invested", dates: c.dates, values: c.invested, is_reference: true, color: ecTheme().muted },
      { name: "Investment Value", dates: c.dates, values: c.value, color: ecTheme().accent }
    ], { yTitle: "Amount (₹)", yFormatter: v => fmtINR(v, 0), valueFormatter: v => fmtINR(v, 2), zoom: true });

    txRows = data.transactions || [];
    page = 1;
    renderTable();

    ecBarChart("sipContribChart",
      txRows.map(t => t.transaction_date),
      [{ name: "Monthly Contribution", values: txRows.map(t => t.amount), color: ecTheme().accent }],
      { yTitle: "INR (₹)", yFormatter: v => fmtINR(v, 0), valueFormatter: v => fmtINR(v, 0) }
    );

    ecLineChart("sipUnitsChart", [
      { name: "Cumulative Units", dates: c.dates, values: c.units, color: ecTheme().mint }
    ], { yTitle: "Units", yFormatter: v => Number(v).toFixed(0), valueFormatter: v => Number(v).toFixed(4) });

    ecLineChart("sipGainChart", [
      { name: "Unrealized Gain/Loss", dates: c.dates, values: c.gain, color: ecTheme().pos }
    ], { yTitle: "Gain / Loss (₹)", yFormatter: v => fmtINR(v, 0), valueFormatter: v => fmtINR(v, 2) });

    const yr = c.yearly || [];
    ecBarChart("sipYearlyChart", yr.map(r => String(r.year)), [
      { name: "Cum. Invested", values: yr.map(r => r.invested), color: ecTheme().muted },
      { name: "Year-End Value", values: yr.map(r => r.value), color: ecTheme().accent }
    ], { yTitle: "Amount (₹)", yFormatter: v => fmtINR(v, 0), valueFormatter: v => fmtINR(v, 0) });

    if (data.reference) {
      ecLineChart("sipRefChart", [
        { name: data.scheme_name, dates: c.dates, values: c.value, color: ecTheme().accent },
        { name: data.reference.scheme_name, dates: data.reference.dates, values: data.reference.value, is_reference: true, color: ecTheme().mint }
      ], { yTitle: "Value (₹)", yFormatter: v => fmtINR(v, 0), valueFormatter: v => fmtINR(v, 2) });
    } else {
      ecLineChart("sipRefChart", [
        { name: data.scheme_name, dates: c.dates, values: c.value, color: ecTheme().accent }
      ], { yTitle: "Value (₹)", yFormatter: v => fmtINR(v, 0), valueFormatter: v => fmtINR(v, 2) });
    }

    const cons = data.consistency || {};
    document.getElementById("scWin").textContent = cons.valid_windows || 0;
    document.getElementById("scMin").textContent = cons.min_xirr !== undefined ? fmtPct(cons.min_xirr, true) : "—";
    document.getElementById("scMax").textContent = cons.max_xirr !== undefined ? fmtPct(cons.max_xirr, true) : "—";
    document.getElementById("scAvg").textContent = cons.avg_xirr !== undefined ? fmtPct(cons.avg_xirr, true) : "—";
    document.getElementById("scMed").textContent = cons.median_xirr !== undefined ? fmtPct(cons.median_xirr, true) : "—";
    document.getElementById("scPos").textContent = cons.positive_pct !== undefined ? fmtPct(cons.positive_pct, true) : "—";
    document.getElementById("sipConsSub").textContent = cons.window_months ? `Rolling ${cons.window_months}-month SIP windows` : "";

    if (cons.histogram) {
      ecBarChart("sipConsChart", cons.histogram.bins, [
        { name: "Windows", values: cons.histogram.counts, color: ecTheme().mint }
      ], { yTitle: "Window Count", rotate: 20, gridBottom: 56 });
    }
  });

  async function downloadExport(endpoint, filename) {
    const resp = await fetch(endpoint, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payloadFromInputs())
    });
    if (!resp.ok) return;
    const blob = await resp.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url; a.download = filename; a.click();
    URL.revokeObjectURL(url);
  }
  document.getElementById("sipCsvBtn").addEventListener("click", () => downloadExport("/api/sip-analysis/export/csv", "sip_performance_report.csv"));
  document.getElementById("sipPdfBtn").addEventListener("click", () => downloadExport("/api/sip-analysis/export/pdf", "sip_performance_report.pdf"));
})();

