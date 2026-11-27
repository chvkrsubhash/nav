(() => {
  let selectedScheme = null;
  let selectedRef = null;
  const errBox = document.getElementById("msError");
  const resBox = document.getElementById("msResults");

  attachFundSearch(document.getElementById("msSchemeInput"), document.getElementById("msSchemeResults"), (item) => {
    selectedScheme = item;
    document.getElementById("msSchemeInput").value = item.scheme_name;
    document.getElementById("msSchemeLabel").textContent = `${item.scheme_name} (${item.scheme_code})`;
  });

  attachFundSearch(document.getElementById("msRefInput"), document.getElementById("msRefResults"), (item) => {
    selectedRef = item;
    document.getElementById("msRefInput").value = item.scheme_name;
    document.getElementById("msRefLabel").textContent = `${item.scheme_name} (${item.scheme_code})`;
  });

  document.getElementById("msDur").addEventListener("change", (e) => {
    document.querySelectorAll(".ms-custom").forEach((el) => el.classList.toggle("d-none", e.target.value !== "CUSTOM"));
  });

  document.getElementById("msRunBtn").addEventListener("click", async () => {
    errBox.classList.add("d-none");
    if (!selectedScheme) {
      errBox.textContent = "Please search and select a mutual fund scheme.";
      errBox.classList.remove("d-none");
      return;
    }

    const resp = await fetch("/api/monthly-seasonality", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        scheme_code: selectedScheme.scheme_code,
        reference_code: selectedRef ? selectedRef.scheme_code : null,
        start_year: document.getElementById("msStartYear").value || null,
        end_year: document.getElementById("msEndYear").value || null,
        duration: document.getElementById("msDur").value,
        start_date: document.getElementById("msCustomStart").value || null,
        end_date: document.getElementById("msCustomEnd").value || null
      })
    });
    const data = await resp.json();
    if (!resp.ok || data.error) {
      errBox.textContent = data.error || "Seasonality analysis failed.";
      errBox.classList.remove("d-none");
      resBox.classList.add("d-none");
      return;
    }

    resBox.classList.remove("d-none");
    const s = data.summary;
    document.getElementById("msBestMY").textContent = s.best_month_year;
    document.getElementById("msBestRet").textContent = fmtPct(s.best_monthly_return, true);
    document.getElementById("msWorstMY").textContent = s.worst_month_year;
    document.getElementById("msWorstRet").textContent = fmtPct(s.worst_monthly_return, true);
    document.getElementById("msMostCons").textContent = s.most_consistent_month;
    document.getElementById("msMostWR").textContent = s.most_consistent_win_rate !== null ? fmtPct(s.most_consistent_win_rate, true) : "N/A";
    document.getElementById("msLeastCons").textContent = s.least_consistent_month;
    document.getElementById("msLeastWR").textContent = s.least_consistent_win_rate !== null ? fmtPct(s.least_consistent_win_rate, true) : "N/A";
    document.getElementById("msAvgRet").textContent = fmtPct(s.avg_monthly_return, true);
    document.getElementById("msMedRet").textContent = fmtPct(s.median_monthly_return, true);
    document.getElementById("msVol").textContent = s.monthly_volatility !== null ? fmtPct(s.monthly_volatility, true) : "N/A";
    document.getElementById("msWinPct").textContent = fmtPct(s.winning_months_pct, true);
    document.getElementById("msPosStreak").textContent = `${s.longest_positive_streak} mo`;
    document.getElementById("msNegStreak").textContent = `${s.longest_negative_streak} mo`;
    document.getElementById("msObsCount").textContent = s.total_observations;

    // 1. Heatmap
    const hm = data.heatmap;
    const h = Math.max(380, hm.years.length * 26 + 120);
    document.getElementById("msHeatmapChart").style.height = h + "px";
    ecHeatmapChart("msHeatmapChart", hm.months, hm.years, hm.matrix);

    const cal = data.calendar_table;
    const labelsN = cal.map((r) => `${r.month_abbr} (n=${r.observations})`);

    ecBarChart("msAvgChart", labelsN, [{ name: "Avg Return", values: cal.map((r) => r.avg_return ?? 0) }], {
      posNeg: true, rotate: 25, yTitle: "Avg Return (%)", yFormatter: v => v + "%", gridBottom: 55
    });
    ecBarChart("msMedChart", labelsN, [{ name: "Median Return", values: cal.map((r) => r.median_return ?? 0) }], {
      posNeg: true, rotate: 25, yTitle: "Median Return (%)", yFormatter: v => v + "%", gridBottom: 55
    });
    ecBarChart("msWinChart", labelsN, [{ name: "Win Rate", values: cal.map((r) => r.win_rate ?? 0), color: ecTheme().accent }], {
      rotate: 25, yTitle: "Win Rate (%)", yFormatter: v => v + "%", gridBottom: 55
    });
    ecBarChart("msDistChart", data.distribution.bins, [{ name: "Months", values: data.distribution.counts, color: ecTheme().mint }], {
      rotate: 25, yTitle: "Frequency", gridBottom: 60
    });

    const ext = [...data.extremes.best, ...data.extremes.worst];
    ecBarChart("msExtremesChart", ext.map((x) => x.label), [{ name: "Return", values: ext.map((x) => x.return_pct) }], {
      posNeg: true, yTitle: "Return (%)", yFormatter: v => v + "%"
    });

    const refSeries = [{ name: data.scheme_name, values: cal.map((r) => r.avg_return ?? 0), color: ecTheme().accent }];
    if (data.ref_comparison) {
      refSeries.push({ name: data.ref_comparison.name, values: data.ref_comparison.avg_by_month.map((v) => v ?? 0), color: ecTheme().mint });
    }
    ecBarChart("msRefChart", cal.map((r) => r.month_abbr), refSeries, { yTitle: "Avg Return (%)", yFormatter: v => v + "%" });

    const tbody = document.getElementById("msCalBody");
    tbody.innerHTML = "";
    cal.forEach((r) => {
      const tr = document.createElement("tr");
      tr.innerHTML = `
        <td class="fw-semibold">${r.month}</td>
        <td class="text-end">${r.observations}</td>
        <td class="text-end fmt-pos">${r.positive_count}</td>
        <td class="text-end fmt-neg">${r.negative_count}</td>
        <td class="text-end">${r.zero_count}</td>
        <td class="text-end ${returnColorClass(r.avg_return)}">${r.avg_return !== null ? fmtPct(r.avg_return, true) : "N/A"}</td>
        <td class="text-end ${returnColorClass(r.median_return)}">${r.median_return !== null ? fmtPct(r.median_return, true) : "N/A"}</td>
        <td class="text-end fmt-pos">${r.max_return !== null ? fmtPct(r.max_return, true) : "N/A"}</td>
        <td class="text-end fmt-neg">${r.min_return !== null ? fmtPct(r.min_return, true) : "N/A"}</td>
        <td class="text-end">${r.std_dev !== null ? fmtPct(r.std_dev, true) : "N/A"}</td>
        <td class="text-end fw-semibold">${r.win_rate !== null ? fmtPct(r.win_rate, true) : "N/A"}</td>
      `;
      tbody.appendChild(tr);
    });
  });
})();

