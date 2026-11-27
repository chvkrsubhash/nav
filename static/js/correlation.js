(() => {
  const MAX_FUNDS = 7;
  let selectedFunds = [];
  let selectedRef = null;
  let activeDur = "3Y";

  const chipsWrap = document.getElementById("corrChips");
  const refWrap = document.getElementById("corrRefChip");
  const errBox = document.getElementById("corrError");
  const resBox = document.getElementById("corrResults");

  function renderChips() {
    chipsWrap.innerHTML = "";
    selectedFunds.forEach((f) => {
      const span = document.createElement("span");
      span.className = "chip-badge";
      span.textContent = `${f.scheme_name} (${f.scheme_code})`;
      const btn = document.createElement("button");
      btn.type = "button";
      btn.textContent = "×";
      btn.addEventListener("click", () => {
        selectedFunds = selectedFunds.filter((x) => x.scheme_code !== f.scheme_code);
        renderChips();
      });
      span.appendChild(btn);
      chipsWrap.appendChild(span);
    });

    refWrap.innerHTML = "";
    if (selectedRef) {
      const span = document.createElement("span");
      span.className = "chip-badge";
      span.textContent = `Ref: ${selectedRef.scheme_name}`;
      const btn = document.createElement("button");
      btn.type = "button";
      btn.textContent = "×";
      btn.addEventListener("click", () => { selectedRef = null; renderChips(); });
      span.appendChild(btn);
      refWrap.appendChild(span);
    }
  }

  attachFundSearch(document.getElementById("corrFundInput"), document.getElementById("corrFundResults"), (item) => {
    if (selectedFunds.some((x) => x.scheme_code === item.scheme_code)) return;
    if (selectedFunds.length >= MAX_FUNDS) { alert(`Maximum ${MAX_FUNDS} schemes allowed.`); return; }
    selectedFunds.push(item);
    document.getElementById("corrFundInput").value = "";
    renderChips();
  });

  attachFundSearch(document.getElementById("corrRefInput"), document.getElementById("corrRefResults"), (item) => {
    selectedRef = item;
    document.getElementById("corrRefInput").value = "";
    renderChips();
  });

  document.getElementById("corrClearBtn").addEventListener("click", () => {
    selectedFunds = []; selectedRef = null; renderChips();
    resBox.classList.add("d-none"); errBox.classList.add("d-none");
  });

  document.querySelectorAll("#corrDurBtns button").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll("#corrDurBtns button").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      activeDur = btn.dataset.dur;
      document.querySelectorAll(".corr-custom").forEach((el) => el.classList.toggle("d-none", activeDur !== "CUSTOM"));
    });
  });

  function corrCellClass(r) {
    if (r === null || r === undefined) return "corr-weak";
    if (r >= 0.80) return "corr-vstrong-pos";
    if (r >= 0.60) return "corr-strong-pos";
    if (r >= 0.30) return "corr-mod-pos";
    if (r > -0.30) return "corr-weak";
    if (r >= -0.60) return "corr-mod-neg";
    if (r >= -0.80) return "corr-strong-neg";
    return "corr-vstrong-neg";
  }

  async function runCorrelation(pairA = 0, pairB = 1) {
    errBox.classList.add("d-none");
    if (selectedFunds.length < 2) {
      errBox.textContent = "Please select at least 2 mutual fund schemes.";
      errBox.classList.remove("d-none");
      return;
    }

    const resp = await fetch("/api/correlation", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        scheme_codes: selectedFunds.map((f) => f.scheme_code),
        reference_code: selectedRef ? selectedRef.scheme_code : null,
        duration: activeDur,
        start_date: document.getElementById("corrStart").value || null,
        end_date: document.getElementById("corrEnd").value || null,
        frequency: document.getElementById("corrFreq").value,
        method: document.getElementById("corrMethod").value,
        pair_a: pairA,
        pair_b: pairB
      })
    });
    const data = await resp.json();
    if (!resp.ok || data.error) {
      errBox.textContent = data.error || "Correlation failed.";
      errBox.classList.remove("d-none");
      resBox.classList.add("d-none");
      return;
    }

    resBox.classList.remove("d-none");
    const s = data.summary;
    document.getElementById("ckCount").textContent = s.fund_count;
    document.getElementById("ckAvg").textContent = s.avg_correlation !== null ? s.avg_correlation.toFixed(2) : "N/A";
    document.getElementById("ckHigh").textContent = s.highest_pair ? s.highest_pair.value.toFixed(2) : "N/A";
    document.getElementById("ckHighSub").textContent = s.highest_pair ? s.highest_pair.label : "—";
    document.getElementById("ckLow").textContent = s.lowest_pair ? s.lowest_pair.value.toFixed(2) : "N/A";
    document.getElementById("ckLowSub").textContent = s.lowest_pair ? s.lowest_pair.label : "—";
    document.getElementById("ckCounts").textContent = `${s.strong_positive_pairs} / ${s.negative_pairs}`;
    document.getElementById("ckCov").textContent = s.common_start ? `${s.common_start} – ${s.common_end}` : "N/A";

    // Render Correlation Matrix
    const thead = document.getElementById("corrMatrixHead");
    const tbody = document.getElementById("corrMatrixBody");
    thead.innerHTML = ""; tbody.innerHTML = "";
    const trH = document.createElement("tr");
    trH.innerHTML = "<th>Scheme</th>" + data.names.map((nm) => `<th class="text-end" title="${nm}">${nm.slice(0, 20)}</th>`).join("");
    thead.appendChild(trH);

    data.matrix.forEach((row, i) => {
      const tr = document.createElement("tr");
      const tdN = document.createElement("td");
      tdN.className = "fw-semibold";
      tdN.title = data.names[i];
      tdN.textContent = data.names[i].slice(0, 32);
      tr.appendChild(tdN);
      row.forEach((val, j) => {
        const td = document.createElement("td");
        td.className = `text-end font-mono ${corrCellClass(val)}`;
        td.title = `${data.names[i]} vs ${data.names[j]} (${data.pair_counts[i][j]} paired obs.)`;
        td.textContent = val !== null ? val.toFixed(2) : "N/A";
        tr.appendChild(td);
      });
      tbody.appendChild(tr);
    });

    // Pair selectors
    const selA = document.getElementById("pairSelA");
    const selB = document.getElementById("pairSelB");
    selA.innerHTML = ""; selB.innerHTML = "";
    data.names.forEach((nm, idx) => {
      selA.add(new Option(nm.slice(0, 24), idx, false, idx === pairA));
      selB.add(new Option(nm.slice(0, 24), idx, false, idx === pairB));
    });

    // Scatter & Rolling charts
    const ps = data.pair_scatter;
    ecScatterChart("corrScatterChart", ps.points.map((p) => ({ name: p.date, x: p.x, y: p.y })), {
      xTitle: `${ps.fund_a.slice(0, 22)} (%)`,
      yTitle: `${ps.fund_b.slice(0, 22)} (%)`,
      symbolSize: 6
    });

    const rc = data.rolling_correlation;
    document.getElementById("corrRollSub").textContent = `${rc.window}-period rolling window`;
    ecLineChart("corrRollChart", [{
      name: "Rolling Correlation", dates: rc.dates, values: rc.values, color: ecTheme().accent, area: false
    }], { yTitle: "Correlation", yFormatter: v => Number(v).toFixed(2), valueFormatter: v => v !== null ? Number(v).toFixed(3) : "N/A" });

    if (data.growth_chart && data.growth_chart.length > 0) {
      ecLineChart("corrGrowthChart", data.growth_chart, {
        yTitle: "Value (₹)", yFormatter: v => fmtINR(v, 0), valueFormatter: v => fmtINR(v, 2), area: false
      });
    }

    const ptBody = document.getElementById("corrPairBody");
    ptBody.innerHTML = "";
    data.pairwise_table.forEach((r) => {
      const tr = document.createElement("tr");
      tr.innerHTML = `
        <td>${r.fund_a}</td>
        <td>${r.fund_b}</td>
        <td class="text-end font-mono fw-semibold">${r.correlation !== null ? r.correlation.toFixed(2) : "N/A"}</td>
        <td>${r.interpretation}</td>
        <td class="text-end font-mono">${r.paired_observations}</td>
        <td class="small text-muted">${r.start_date || "—"} to ${r.end_date || "—"}</td>
      `;
      ptBody.appendChild(tr);
    });
  }

  document.getElementById("corrRunBtn").addEventListener("click", () => runCorrelation(0, 1));
  document.getElementById("pairSelA").addEventListener("change", () => runCorrelation(Number(document.getElementById("pairSelA").value), Number(document.getElementById("pairSelB").value)));
  document.getElementById("pairSelB").addEventListener("change", () => runCorrelation(Number(document.getElementById("pairSelA").value), Number(document.getElementById("pairSelB").value)));
})();

