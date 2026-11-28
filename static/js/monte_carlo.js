(() => {
  let selectedFund = null;
  let lastSimData = null;
  const errBox = document.getElementById("mcSimError");
  const resBox = document.getElementById("mcSimResults");

  attachFundSearch(document.getElementById("mcFundInput"), document.getElementById("mcFundResults"), (item) => {
    selectedFund = item;
    document.getElementById("mcFundInput").value = item.scheme_name;
    document.getElementById("mcFundLabel").textContent = `${item.scheme_name} (${item.scheme_code})`;
    if (item.first_nav_date && !document.getElementById("mcCalStart").value) {
      document.getElementById("mcCalStart").value = item.first_nav_date;
    }
  });

  document.getElementById("mcSimBtn").addEventListener("click", async () => {
    errBox.classList.add("d-none");
    if (!selectedFund) {
      errBox.textContent = "Please search and select a mutual fund scheme for calibration.";
      errBox.classList.remove("d-none");
      return;
    }

    const resp = await fetch("/api/monte-carlo", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        scheme_code: selectedFund.scheme_code,
        start_date: document.getElementById("mcCalStart").value || null,
        end_date: document.getElementById("mcCalEnd").value || null,
        method: document.getElementById("mcMethod").value,
        num_paths: Number(document.getElementById("mcPaths").value),
        initial_investment: Number(document.getElementById("mcInitAmt").value || 0),
        monthly_investment: Number(document.getElementById("mcMonthlyAmt").value || 0),
        years: Number(document.getElementById("mcYears").value || 10),
        target_value: document.getElementById("mcTarget").value || null,
        seed: document.getElementById("mcSeed").value || null
      })
    });
    const data = await resp.json();
    if (!resp.ok || data.error) {
      errBox.textContent = data.error || "Monte Carlo simulation failed.";
      errBox.classList.remove("d-none");
      resBox.classList.add("d-none");
      return;
    }

    resBox.classList.remove("d-none");
    lastSimData = data;
    const s = data.summary;
    document.getElementById("mkInv").textContent = fmtINR(s.total_invested, 0);
    document.getElementById("mkDrift").textContent = fmtPct(s.estimated_drift_pct, true);
    document.getElementById("mkVol").textContent = fmtPct(s.estimated_volatility_pct, true);
    document.getElementById("mkMean").textContent = fmtINR(s.mean_final_value, 0);
    document.getElementById("mkMed").textContent = fmtINR(s.median_final_value, 0);
    document.getElementById("mkLoss").textContent = fmtPct(s.loss_frequency_pct, true);
    document.getElementById("mkP5").textContent = fmtINR(s.p5_final_value, 0);
    document.getElementById("mkP25").textContent = fmtINR(s.p25_final_value, 0);
    document.getElementById("mkP75").textContent = fmtINR(s.p75_final_value, 0);
    document.getElementById("mkP95").textContent = fmtINR(s.p95_final_value, 0);
    document.getElementById("mkTargetFreq").textContent = s.target_achievement_pct !== null ? fmtPct(s.target_achievement_pct, true) : "N/A";
    document.getElementById("mkCalib").textContent = `${s.calibration_start} – ${s.calibration_end}`;

    // Fan Chart with stacked percentile bands
    const f = data.fan_chart;
    ecRegister("mcFanChart", () => {
      const chart = ecInit("mcFanChart");
      if (!chart) return;
      const t = ecTheme();
      const bandOuterDiff = f.p95.map((v, i) => Math.max(0, v - f.p5[i]));
      const bandInnerDiff = f.p75.map((v, i) => Math.max(0, v - f.p25[i]));

      const sampleSeries = (f.sample_paths || []).slice(0, 5).map((sp, i) => ({
        name: `Sample ${i + 1}`,
        type: "line",
        data: sp,
        showSymbol: false,
        silent: true,
        lineStyle: { width: 1, opacity: 0.25, color: t.muted }
      }));

      chart.setOption({
        backgroundColor: "transparent",
        tooltip: {
          trigger: "axis",
          confine: true,
          backgroundColor: t.tooltipBg,
          borderColor: t.tooltipBorder,
          textStyle: { color: t.text, fontSize: 11 },
          valueFormatter: v => v !== undefined ? fmtINR(v, 0) : "—"
        },
        legend: {
          bottom: 4,
          data: ["5th Percentile", "Median (50th)", "95th Percentile", "Total Invested"],
          textStyle: { color: t.muted, fontSize: 11 }
        },
        grid: { left: 72, right: 20, top: 20, bottom: 44 },
        xAxis: { type: "category", data: f.labels, boundaryGap: false, axisLabel: { color: t.muted, fontSize: 10 }, axisLine: { lineStyle: { color: t.axis } } },
        yAxis: { type: "value", axisLabel: { color: t.muted, fontSize: 10, formatter: v => fmtINR(v, 0) }, splitLine: { lineStyle: { color: t.grid, type: "dashed" } } },
        series: [
          { name: "p5_base", type: "line", stack: "outer", data: f.p5, showSymbol: false, lineStyle: { opacity: 0 }, areaStyle: { opacity: 0 }, silent: true },
          { name: "5th–95th Band", type: "line", stack: "outer", data: bandOuterDiff, showSymbol: false, lineStyle: { opacity: 0 }, areaStyle: { color: t.accent + "18" }, silent: true },
          { name: "p25_base", type: "line", stack: "inner", data: f.p25, showSymbol: false, lineStyle: { opacity: 0 }, areaStyle: { opacity: 0 }, silent: true },
          { name: "25th–75th Band", type: "line", stack: "inner", data: bandInnerDiff, showSymbol: false, lineStyle: { opacity: 0 }, areaStyle: { color: t.accent + "30" }, silent: true },
          ...sampleSeries,
          { name: "5th Percentile", type: "line", data: f.p5, showSymbol: false, lineStyle: { width: 1.5, type: "dashed", color: t.neg } },
          { name: "Median (50th)", type: "line", data: f.p50, showSymbol: false, lineStyle: { width: 2.5, color: t.accent } },
          { name: "95th Percentile", type: "line", data: f.p95, showSymbol: false, lineStyle: { width: 1.5, type: "dashed", color: t.pos } },
          { name: "Total Invested", type: "line", data: f.invested, showSymbol: false, lineStyle: { width: 2, type: "dotted", color: t.warn } }
        ]
      }, true);
    });

    ecBarChart("mcHistChart", data.final_histogram.bins, [
      { name: "Simulated Paths", values: data.final_histogram.counts, color: ecTheme().accent }
    ], { rotate: 30, yTitle: "Path Count", gridBottom: 68 });

    ecBarChart("mcGainChart", data.gain_histogram.bins, [
      { name: "Paths", values: data.gain_histogram.counts, color: ecTheme().mint }
    ], { rotate: 30, yTitle: "Path Count", gridBottom: 60 });
  });

  document.getElementById("mcPdfBtn").addEventListener("click", async () => {
    if (!lastSimData) {
      errBox.textContent = "Run a simulation first before exporting PDF.";
      errBox.classList.remove("d-none");
      return;
    }
    const charts = [];
    if (typeof echarts !== "undefined") {
      const t = ecTheme();
      const chartDefs = [
        ["mcFanChart", "1. Investment Simulation Fan Chart"],
        ["mcHistChart", "2. Final Investment Value Distribution"],
        ["mcGainChart", "3. Simulated Gain / Loss Distribution"]
      ];
      chartDefs.forEach(([id, title]) => {
        const el = document.getElementById(id);
        const inst = el ? echarts.getInstanceByDom(el) : null;
        if (inst) {
          try {
            const url = inst.getDataURL({ type: "png", pixelRatio: 2, backgroundColor: t.bg });
            if (url && url.startsWith("data:image/png")) charts.push([title, url]);
          } catch (e) {}
        }
      });
    }
    const payload = Object.assign({}, lastSimData, { charts });
    const resp = await fetch("/api/monte-carlo/export/pdf", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload)
    });
    if (!resp.ok) return;
    const blob = await resp.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url; a.download = "monte_carlo_report.pdf"; a.click();
    URL.revokeObjectURL(url);
  });
})();

