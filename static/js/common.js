/* ============================================================
   NAV Research — common.js
   Theme system, Apache ECharts 5 engine, formatting, fund search, disclaimer
   ============================================================ */

/* ── Theme System ─────────────────────────────────────────── */
const THEME_KEY = 'navresearch_theme';

function getTheme() {
  return localStorage.getItem(THEME_KEY) || 'light';
}

function applyTheme(theme) {
  document.documentElement.setAttribute('data-theme', theme);
  localStorage.setItem(THEME_KEY, theme);
  updateThemeBtn(theme);
  replotAllCharts();
}

function updateThemeBtn(theme) {
  const btn = document.getElementById('themeToggleBtn');
  if (!btn) return;
  if (theme === 'dark') {
    btn.innerHTML = `<svg xmlns="http://www.w3.org/2000/svg" width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.93 4.93l1.41 1.41M17.66 17.66l1.41 1.41M2 12h2M20 12h2M6.34 17.66l-1.41 1.41M19.07 4.93l-1.41 1.41"/></svg><span>Theme: Neon Dark</span>`;
  } else {
    btn.innerHTML = `<svg xmlns="http://www.w3.org/2000/svg" width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 3a6 6 0 0 0 9 9 9 9 0 1 1-9-9Z"/></svg><span>Theme: Milky Light</span>`;
  }
}

function toggleTheme() {
  applyTheme(getTheme() === 'dark' ? 'light' : 'dark');
}

/* ── Sidebar Collapse ─────────────────────────────────────── */
const SIDEBAR_KEY = 'navresearch_sidebar';

function initSidebar() {
  const sidebar = document.getElementById('appSidebar');
  const mainArea = document.querySelector('.main-area');
  if (!sidebar) return;

  const collapsed = localStorage.getItem(SIDEBAR_KEY) === 'collapsed';
  if (collapsed) {
    sidebar.classList.add('collapsed');
    if (mainArea) mainArea.classList.add('sidebar-collapsed');
  }

  const overlay = document.createElement('div');
  overlay.className = 'sidebar-overlay';
  overlay.id = 'sidebarOverlay';
  document.body.appendChild(overlay);
  overlay.addEventListener('click', closeMobileSidebar);

  updateCollapseBtn(collapsed);
}

function toggleSidebar() {
  const sidebar = document.getElementById('appSidebar');
  const mainArea = document.querySelector('.main-area');
  if (!sidebar) return;

  const isMobile = window.innerWidth <= 1024;
  if (isMobile) {
    const isOpen = sidebar.classList.contains('mobile-open');
    sidebar.classList.toggle('mobile-open', !isOpen);
    const overlay = document.getElementById('sidebarOverlay');
    if (overlay) overlay.classList.toggle('active', !isOpen);
    return;
  }

  const isCollapsed = sidebar.classList.contains('collapsed');
  sidebar.classList.toggle('collapsed', !isCollapsed);
  if (mainArea) mainArea.classList.toggle('sidebar-collapsed', !isCollapsed);
  localStorage.setItem(SIDEBAR_KEY, !isCollapsed ? 'collapsed' : 'expanded');
  updateCollapseBtn(!isCollapsed);
  setTimeout(resizeAllECharts, 250);
}

function closeMobileSidebar() {
  const sidebar = document.getElementById('appSidebar');
  if (sidebar) sidebar.classList.remove('mobile-open');
  const overlay = document.getElementById('sidebarOverlay');
  if (overlay) overlay.classList.remove('active');
}

function updateCollapseBtn(isCollapsed) {
  const btn = document.getElementById('sidebarCollapseBtn');
  if (!btn) return;
  btn.title = isCollapsed ? 'Expand sidebar' : 'Collapse sidebar';
}

/* ── Chart Colors & Theme Tokens ──────────────────────────── */
function getChartColors() {
  return getTheme() === 'dark'
    ? ['#6485FF', '#34F5B5', '#FBBF24', '#A78BFA', '#FB7185', '#22D3EE', '#94A3B8', '#F1F5F9']
    : ['#3457FF', '#00D9A5', '#D97706', '#7C3AED', '#E5484D', '#0284C7', '#64748B', '#141C24'];
}

let CHART_COLORS = getChartColors();

function ecTheme() {
  const dark = getTheme() === 'dark';
  return {
    dark,
    bg:            dark ? '#111827' : '#FFFFFF',
    elevated:      dark ? '#182131' : '#F7F8F5',
    text:          dark ? '#F1F5F9' : '#141C24',
    muted:         dark ? '#94A3B8' : '#64748B',
    grid:          dark ? '#1E293B' : '#ECEFE9',
    axis:          dark ? '#334155' : '#D1D5D1',
    tooltipBg:     dark ? 'rgba(17, 24, 39, 0.96)' : 'rgba(255, 255, 255, 0.97)',
    tooltipBorder: dark ? '#334155' : '#E4E8E2',
    accent:        dark ? '#6485FF' : '#3457FF',
    mint:          dark ? '#34F5B5' : '#00D9A5',
    pos:           dark ? '#34D399' : '#059669',
    neg:           dark ? '#FB7185' : '#E5484D',
    warn:          dark ? '#FBBF24' : '#D97706',
    colors:        getChartColors()
  };
}

/* ── Apache ECharts 5 Engine ──────────────────────────────── */
window._ecRegistry = window._ecRegistry || {};

function ecInit(domId) {
  if (typeof echarts === 'undefined') return null;
  const el = document.getElementById(domId);
  if (!el) return null;
  let inst = echarts.getInstanceByDom(el);
  if (!inst) {
    inst = echarts.init(el, null, { renderer: 'canvas' });
  }
  return inst;
}

function ecRegister(domId, renderFn) {
  window._ecRegistry[domId] = renderFn;
  renderFn();
}

function ecDispose(domId) {
  if (typeof echarts === 'undefined') return;
  const el = document.getElementById(domId);
  if (el) {
    const inst = echarts.getInstanceByDom(el);
    if (inst) inst.dispose();
  }
  delete window._ecRegistry[domId];
}

function resizeAllECharts() {
  if (typeof echarts === 'undefined') return;
  Object.keys(window._ecRegistry).forEach(id => {
    const el = document.getElementById(id);
    if (el) {
      const inst = echarts.getInstanceByDom(el);
      if (inst) inst.resize();
    }
  });
}

window.addEventListener('resize', resizeAllECharts);

/* Line / Area Chart */
function ecLineChart(domId, seriesList, opts = {}) {
  ecRegister(domId, () => {
    const chart = ecInit(domId);
    if (!chart) return;
    const t = ecTheme();
    const xData = opts.xData || (seriesList[0] ? seriesList[0].dates : []);
    const showZoom = opts.zoom === true;
    const showArea = opts.area !== false && seriesList.length <= 2;

    const ecSeries = seriesList.map((s, idx) => {
      const color = s.color || t.colors[idx % t.colors.length];
      const ser = {
        name: s.name,
        type: 'line',
        data: s.values,
        smooth: opts.smooth !== undefined ? opts.smooth : 0.15,
        showSymbol: false,
        symbolSize: 5,
        lineStyle: {
          width: s.width || (s.is_reference ? 2 : 2.2),
          color: color,
          type: s.dash || s.is_reference ? 'dashed' : 'solid'
        },
        itemStyle: { color: color },
        emphasis: { focus: 'series' }
      };
      if (showArea || s.area) {
        ser.areaStyle = {
          color: new echarts.graphic.LinearGradient(0, 0, 0, 1, [
            { offset: 0, color: color + (t.dark ? '38' : '28') },
            { offset: 1, color: color + '02' }
          ])
        };
      }
      if (s.markArea) ser.markArea = s.markArea;
      if (s.markPoint) ser.markPoint = s.markPoint;
      return ser;
    });

    if (opts.extraSeries) {
      opts.extraSeries.forEach(es => ecSeries.push(es));
    }

    const option = {
      backgroundColor: 'transparent',
      animationDuration: 350,
      tooltip: {
        trigger: 'axis',
        confine: true,
        backgroundColor: t.tooltipBg,
        borderColor: t.tooltipBorder,
        borderWidth: 1,
        textStyle: { color: t.text, fontSize: 11, fontFamily: "'Inter', sans-serif" },
        axisPointer: { type: 'cross', lineStyle: { color: t.axis, type: 'dashed' } },
        valueFormatter: opts.valueFormatter
      },
      legend: seriesList.length > 1 ? {
        type: 'scroll',
        bottom: showZoom ? 38 : 6,
        padding: [4, 10],
        textStyle: { color: t.muted, fontSize: 11 },
        pageTextStyle: { color: t.muted },
        icon: 'roundRect',
        itemWidth: 12,
        itemHeight: 3
      } : undefined,
      grid: {
        left: opts.gridLeft || 64,
        right: opts.gridRight || 20,
        top: opts.gridTop || 18,
        bottom: (seriesList.length > 1 ? 44 : 20) + (showZoom ? 40 : 0),
        containLabel: false
      },
      xAxis: {
        type: 'category',
        data: xData,
        boundaryGap: false,
        axisLine: { lineStyle: { color: t.axis } },
        axisLabel: { color: t.muted, fontSize: 10, fontFamily: "'IBM Plex Mono', monospace" },
        splitLine: { show: false }
      },
      yAxis: {
        type: 'value',
        name: opts.yTitle || '',
        nameTextStyle: { color: t.muted, fontSize: 10, padding: [0, 0, 0, 10] },
        scale: opts.scale !== false,
        axisLine: { show: false },
        axisLabel: {
          color: t.muted,
          fontSize: 10,
          fontFamily: "'IBM Plex Mono', monospace",
          formatter: opts.yFormatter
        },
        splitLine: { lineStyle: { color: t.grid, type: 'dashed' } }
      },
      dataZoom: showZoom ? [
        { type: 'inside', start: 0, end: 100 },
        {
          type: 'slider', height: 20, bottom: 6,
          borderColor: t.axis,
          fillerColor: t.accent + '22',
          handleStyle: { color: t.accent },
          textStyle: { color: t.muted, fontSize: 10 }
        }
      ] : [{ type: 'inside', start: 0, end: 100 }],
      series: ecSeries
    };
    chart.setOption(option, true);
  });
}

/* Bar Chart (vertical or horizontal) */
function ecBarChart(domId, categories, seriesList, opts = {}) {
  ecRegister(domId, () => {
    const chart = ecInit(domId);
    if (!chart) return;
    const t = ecTheme();
    const horiz = opts.horizontal === true;

    const ecSeries = seriesList.map((s, idx) => {
      const baseColor = s.color || t.colors[idx % t.colors.length];
      return {
        name: s.name || '',
        type: 'bar',
        stack: s.stack,
        barMaxWidth: opts.barMaxWidth || 28,
        data: (s.values || []).map((v, i) => {
          let c = baseColor;
          if (opts.posNeg) {
            c = (v >= 0) ? t.pos : t.neg;
          } else if (s.colors && s.colors[i]) {
            c = s.colors[i];
          }
          return {
            value: v,
            itemStyle: {
              color: c,
              borderRadius: horiz ? [0, 4, 4, 0] : (v >= 0 ? [4, 4, 0, 0] : [0, 0, 4, 4])
            }
          };
        })
      };
    });

    const catAxis = {
      type: 'category',
      data: categories,
      inverse: horiz,
      axisLine: { lineStyle: { color: t.axis } },
      axisLabel: {
        color: t.muted,
        fontSize: 10,
        rotate: horiz ? 0 : (opts.rotate || 0),
        width: horiz ? 145 : undefined,
        overflow: horiz ? 'truncate' : undefined
      },
      splitLine: { show: false }
    };

    const valAxis = {
      type: 'value',
      name: opts.yTitle || '',
      nameTextStyle: { color: t.muted, fontSize: 10 },
      axisLine: { show: false },
      axisLabel: {
        color: t.muted,
        fontSize: 10,
        fontFamily: "'IBM Plex Mono', monospace",
        formatter: opts.yFormatter
      },
      splitLine: { lineStyle: { color: t.grid, type: 'dashed' } }
    };

    chart.setOption({
      backgroundColor: 'transparent',
      animationDuration: 350,
      tooltip: {
        trigger: 'axis',
        confine: true,
        axisPointer: { type: 'shadow' },
        backgroundColor: t.tooltipBg,
        borderColor: t.tooltipBorder,
        borderWidth: 1,
        textStyle: { color: t.text, fontSize: 11 },
        valueFormatter: opts.valueFormatter
      },
      legend: seriesList.length > 1 ? {
        type: 'scroll',
        bottom: 4,
        padding: [4, 10],
        textStyle: { color: t.muted, fontSize: 11 },
        pageTextStyle: { color: t.muted },
        icon: 'roundRect',
        itemWidth: 10,
        itemHeight: 10
      } : undefined,
      grid: {
        left: horiz ? (opts.gridLeft || 155) : (opts.gridLeft || 55),
        right: opts.gridRight || 20,
        top: opts.gridTop || 18,
        bottom: opts.gridBottom || (seriesList.length > 1 ? 46 : (opts.rotate ? 68 : 30)),
        containLabel: !horiz
      },
      xAxis: horiz ? valAxis : catAxis,
      yAxis: horiz ? catAxis : valAxis,
      series: ecSeries
    }, true);
  });
}

/* Donut / Pie Chart */
function ecPieChart(domId, items, opts = {}) {
  ecRegister(domId, () => {
    const chart = ecInit(domId);
    if (!chart) return;
    const t = ecTheme();

    chart.setOption({
      backgroundColor: 'transparent',
      animationDuration: 350,
      tooltip: {
        trigger: 'item',
        confine: true,
        backgroundColor: t.tooltipBg,
        borderColor: t.tooltipBorder,
        borderWidth: 1,
        textStyle: { color: t.text, fontSize: 11 },
        formatter: '{b}: <b>{c}</b> ({d}%)'
      },
      legend: {
        type: 'scroll',
        bottom: 6,
        textStyle: { color: t.muted, fontSize: 11 },
        icon: 'circle',
        itemWidth: 9,
        itemHeight: 9
      },
      series: [{
        type: 'pie',
        radius: ['46%', '72%'],
        center: ['50%', '43%'],
        itemStyle: {
          borderRadius: 6,
          borderColor: t.bg,
          borderWidth: 2
        },
        label: {
          color: t.text,
          fontSize: 11,
          formatter: '{b}\n{d}%'
        },
        data: items.map((it, idx) => ({
          name: it.name,
          value: it.value,
          itemStyle: { color: it.color || t.colors[idx % t.colors.length] }
        }))
      }]
    }, true);
  });
}

/* Scatter Chart */
function ecScatterChart(domId, points, opts = {}) {
  ecRegister(domId, () => {
    const chart = ecInit(domId);
    if (!chart) return;
    const t = ecTheme();

    chart.setOption({
      backgroundColor: 'transparent',
      animationDuration: 350,
      tooltip: {
        trigger: 'item',
        confine: true,
        backgroundColor: t.tooltipBg,
        borderColor: t.tooltipBorder,
        borderWidth: 1,
        textStyle: { color: t.text, fontSize: 11 },
        formatter: p => {
          const d = p.data;
          return `<b>${d.name}</b><br/>${opts.xTitle || 'X'}: <b>${Number(d.value[0]).toFixed(2)}%</b><br/>${opts.yTitle || 'Y'}: <b>${Number(d.value[1]).toFixed(2)}%</b>`;
        }
      },
      grid: { left: 58, right: 24, top: 24, bottom: 44 },
      xAxis: {
        type: 'value',
        name: opts.xTitle || '',
        nameLocation: 'middle',
        nameGap: 26,
        nameTextStyle: { color: t.muted, fontSize: 10 },
        axisLine: { lineStyle: { color: t.axis } },
        axisLabel: { color: t.muted, fontSize: 10, fontFamily: "'IBM Plex Mono', monospace", formatter: '{value}%' },
        splitLine: { lineStyle: { color: t.grid, type: 'dashed' } }
      },
      yAxis: {
        type: 'value',
        name: opts.yTitle || '',
        nameTextStyle: { color: t.muted, fontSize: 10 },
        axisLine: { show: false },
        axisLabel: { color: t.muted, fontSize: 10, fontFamily: "'IBM Plex Mono', monospace", formatter: '{value}%' },
        splitLine: { lineStyle: { color: t.grid, type: 'dashed' } }
      },
      series: [{
        type: 'scatter',
        symbolSize: opts.symbolSize || 12,
        label: opts.showLabels ? {
          show: true,
          position: 'top',
          formatter: p => p.data.shortName || p.data.name,
          color: t.text,
          fontSize: 10
        } : undefined,
        data: points.map((p, idx) => ({
          name: p.name,
          shortName: p.name ? p.name.slice(0, 20) : '',
          value: [p.x, p.y],
          itemStyle: {
            color: p.color || t.colors[idx % t.colors.length],
            opacity: 0.88,
            borderColor: t.bg,
            borderWidth: 1.5
          }
        }))
      }]
    }, true);
  });
}

/* Heatmap Chart */
function ecHeatmapChart(domId, xLabels, yLabels, matrix) {
  ecRegister(domId, () => {
    const chart = ecInit(domId);
    if (!chart) return;
    const t = ecTheme();

    // Reverse yLabels so top-to-bottom matches matrix[0..n-1]
    const yRev = [...yLabels].reverse();
    const dataPoints = [];
    for (let r = 0; r < yLabels.length; r++) {
      const yIdx = yLabels.length - 1 - r;
      for (let c = 0; c < xLabels.length; c++) {
        const val = matrix[r][c];
        if (val !== null && val !== undefined) {
          const lblColor = t.dark
            ? '#F8FAFC'
            : (Math.abs(val) >= 16 ? '#FFFFFF' : '#141C24');
          dataPoints.push({
            value: [c, yIdx, val],
            label: { color: lblColor },
            emphasis: { label: { show: true, color: lblColor, fontWeight: 700 } }
          });
        }
      }
    }

    const colorPalette = t.dark
      ? ['#7F1D1D', '#B91C1C', '#7F2D2D', '#1E293B', '#14532D', '#059669', '#10B981']
      : ['#B91C1C', '#EF4444', '#FECACA', '#F8F9F6', '#A7F3D0', '#10B981', '#047857'];

    chart.setOption({
      backgroundColor: 'transparent',
      animationDuration: 300,
      tooltip: {
        confine: true,
        backgroundColor: t.tooltipBg,
        borderColor: t.tooltipBorder,
        borderWidth: 1,
        textStyle: { color: t.text, fontSize: 11 },
        formatter: p => {
          const yr = xLabels[p.value[0]];
          const cat = yRev[p.value[1]];
          const val = p.value[2];
          const sign = val > 0 ? '+' : '';
          const col = val >= 0 ? t.pos : t.neg;
          return `<div style="font-weight:600;margin-bottom:2px">${cat}</div>` +
                 `<span style="color:${t.muted}">${yr}:</span> <b style="color:${col};font-family:'IBM Plex Mono',monospace">${sign}${val.toFixed(2)}%</b>`;
        }
      },
      grid: {
        left: 205,
        right: 24,
        top: 46,
        bottom: 76
      },
      xAxis: {
        type: 'category',
        data: xLabels,
        position: 'top',
        axisLine: { show: false },
        axisTick: { show: false },
        axisLabel: { color: t.text, fontSize: 11, fontWeight: 600, fontFamily: "'IBM Plex Mono', monospace" },
        splitArea: { show: false }
      },
      yAxis: {
        type: 'category',
        data: yRev,
        axisLine: { show: false },
        axisTick: { show: false },
        axisLabel: { color: t.text, fontSize: 11, width: 188, overflow: 'truncate' },
        splitArea: { show: false }
      },
      visualMap: {
        min: -30,
        max: 30,
        calculable: false,
        orient: 'horizontal',
        left: 'center',
        bottom: 10,
        itemWidth: 14,
        itemHeight: 220,
        text: ['+30%+', '-30%-'],
        textStyle: { color: t.muted, fontSize: 10, fontFamily: "'IBM Plex Mono', monospace" },
        inRange: { color: colorPalette }
      },
      series: [{
        type: 'heatmap',
        data: dataPoints,
        label: {
          show: xLabels.length <= 24,
          fontSize: 10,
          fontFamily: "'IBM Plex Mono', monospace",
          fontWeight: 600,
          color: t.dark ? '#F8FAFC' : '#141C24',
          formatter: p => {
            const v = p.value[2];
            return (v > 0 ? '+' : '') + v.toFixed(1) + '%';
          }
        },
        itemStyle: {
          borderColor: t.bg,
          borderWidth: 2,
          borderRadius: 4
        },
        emphasis: {
          itemStyle: {
            borderColor: t.accent,
            borderWidth: 2
          }
        }
      }]
    }, true);
  });
}

/* Fallback Plotly helper (kept for any legacy chart) */
function basePlotlyLayout(yTitle, extra = {}) {
  const t = ecTheme();
  return Object.assign({
    paper_bgcolor: t.bg,
    plot_bgcolor:  t.bg,
    font: { family: "'Inter', 'IBM Plex Mono', sans-serif", size: 11, color: t.text },
    margin: { l: 60, r: 20, t: 32, b: 48 },
    xaxis: { gridcolor: t.grid, linecolor: t.axis, tickfont: { color: t.muted, size: 10 } },
    yaxis: { title: yTitle ? { text: yTitle, font: { color: t.muted, size: 10 } } : undefined, gridcolor: t.grid, linecolor: t.axis, tickfont: { color: t.muted, size: 10 } },
    legend: { orientation: 'h', y: -0.22, font: { size: 10, color: t.text } },
    hovermode: 'x unified'
  }, extra);
}

/* Re-render all charts on theme switch */
function replotAllCharts() {
  CHART_COLORS = getChartColors();
  if (window._ecRegistry) {
    Object.values(window._ecRegistry).forEach(fn => {
      try { fn(); } catch (e) {}
    });
  }
  if (typeof Plotly !== 'undefined') {
    const t = ecTheme();
    document.querySelectorAll('.chart-box').forEach(el => {
      if (el._fullLayout !== undefined || (el.data && el.data.length > 0)) {
        try {
          Plotly.relayout(el, {
            paper_bgcolor: t.bg,
            plot_bgcolor:  t.bg,
            'font.color': t.text,
            'xaxis.gridcolor': t.grid,
            'yaxis.gridcolor': t.grid
          });
        } catch (e) {}
      }
    });
  }
}

/* ── Formatting Functions ─────────────────────────────────── */
function fmtINR(val, decimals = 2) {
  if (val === null || val === undefined || isNaN(val)) return '—';
  const n = parseFloat(val);
  if (Math.abs(n) >= 1e7) return '₹' + (n / 1e7).toFixed(2) + ' Cr';
  if (Math.abs(n) >= 1e5) return '₹' + (n / 1e5).toFixed(2) + ' L';
  return '₹' + n.toLocaleString('en-IN', { maximumFractionDigits: decimals });
}

function fmtPct(val, alreadyPct = false, decimals = 2) {
  if (val === null || val === undefined || isNaN(val)) return '—';
  const n = alreadyPct ? parseFloat(val) : parseFloat(val) * 100;
  const sign = n > 0 ? '+' : '';
  return sign + n.toFixed(decimals) + '%';
}

function fmtNum(val, decimals = 2) {
  if (val === null || val === undefined || isNaN(val)) return '—';
  return parseFloat(val).toFixed(decimals);
}

/* ── Color Class Functions ────────────────────────────────── */
function returnColorClass(val) {
  if (val === null || val === undefined) return 'fmt-muted';
  if (val > 0) return 'fmt-pos';
  if (val < 0) return 'fmt-neg';
  return 'fmt-muted';
}

function mddColorClass(decVal) {
  if (decVal === null || decVal === undefined) return 'fmt-muted';
  const pct = Math.abs(decVal) * 100.0;
  if (decVal >= 0 || pct === 0) return 'fmt-pos';
  if (pct < 5) return 'fmt-yellow';
  if (pct < 15) return 'fmt-orange';
  if (pct < 30) return 'fmt-neg';
  return 'fmt-severe';
}

function volColorClass(decVal) {
  if (decVal === null || decVal === undefined) return 'fmt-muted';
  const pct = decVal * 100.0;
  if (pct <= 10) return 'fmt-pos';
  if (pct <= 20) return 'fmt-amber';
  if (pct <= 30) return 'fmt-orange';
  return 'fmt-neg';
}

function winMonthsColorClass(pctVal) {
  if (pctVal === null || pctVal === undefined) return 'fmt-muted';
  if (pctVal >= 60) return 'fmt-pos';
  if (pctVal >= 50) return 'fmt-blue';
  if (pctVal >= 30) return 'fmt-amber';
  return 'fmt-neg';
}

function recoveryColorClass(status) {
  if (status === 'Recovered') return 'fmt-blue';
  if (status === 'Not Recovered') return 'fmt-amber';
  if (status === 'No Drawdown') return 'fmt-pos';
  return 'fmt-muted';
}

/* ── Skeleton Helpers ─────────────────────────────────────── */
function showSkeleton(containerId) {
  const el = document.getElementById(containerId);
  if (!el) return;
  el.innerHTML = `
    <div class="skeleton skeleton-line" style="width:60%"></div>
    <div class="skeleton skeleton-line" style="width:80%"></div>
    <div class="skeleton skeleton-line" style="width:45%"></div>
    <div class="skeleton skeleton-chart mt-2"></div>
  `;
}

function hideSkeleton(containerId) {
  const el = document.getElementById(containerId);
  if (el) el.innerHTML = '';
}

function initTooltips() {
  document.querySelectorAll('[data-bs-toggle="tooltip"]').forEach(el => {
    new bootstrap.Tooltip(el, { trigger: 'hover', placement: 'top' });
  });
}

/* ── Fund Not Found Popup ─────────────────────────────────── */
function showFundNotFoundPopup(query) {
  const modalEl = document.getElementById('fundNotFoundModal');
  if (!modalEl || typeof bootstrap === 'undefined') return;
  const qEl = document.getElementById('fnfQueryText');
  if (qEl) qEl.textContent = query ? `"${query}"` : 'your search';
  const btn = document.getElementById('fnfReportBtn');
  if (btn) {
    const pageTitle = document.querySelector('.page-title');
    const pName = pageTitle ? pageTitle.textContent.trim() : '';
    btn.href = `/report?type=${encodeURIComponent('Fund not found')}&q=${encodeURIComponent(query || '')}&page=${encodeURIComponent(pName)}`;
  }
  bootstrap.Modal.getOrCreateInstance(modalEl).show();
}

/* ── Searchable Fund Dropdown Widget ─────────────────────── */
function attachFundSearch(inputEl, resultsEl, onSelect) {
  let timer = null;
  let lastPopupQuery = '';
  let lastWasEmpty = false;

  inputEl.addEventListener('keydown', (e) => {
    if (e.key === 'Enter' && lastWasEmpty && inputEl.value.trim().length >= 2) {
      e.preventDefault();
      resultsEl.style.display = 'none';
      showFundNotFoundPopup(inputEl.value.trim());
    }
  });

  inputEl.addEventListener('input', () => {
    clearTimeout(timer);
    const q = inputEl.value.trim();
    lastWasEmpty = false;
    timer = setTimeout(async () => {
      if (q.length < 1) { resultsEl.style.display = 'none'; return; }
      try {
        const resp = await fetch(`/api/schemes/search?q=${encodeURIComponent(q)}&limit=25`);
        const data = await resp.json();
        resultsEl.innerHTML = '';

        if (!data.results || data.results.length === 0) {
          lastWasEmpty = true;
          const emptyDiv = document.createElement('div');
          emptyDiv.className = 'search-result-item d-flex justify-content-between align-items-center';
          emptyDiv.innerHTML = `<span class="fmt-muted">Fund not found</span><span class="chip-badge m-0">Report to admin</span>`;
          emptyDiv.addEventListener('click', () => {
            resultsEl.style.display = 'none';
            showFundNotFoundPopup(q);
          });
          resultsEl.appendChild(emptyDiv);
          if (q.length >= 3 && q !== lastPopupQuery) {
            lastPopupQuery = q;
            showFundNotFoundPopup(q);
          }
        } else {
          lastWasEmpty = false;
          data.results.forEach(item => {
            const div = document.createElement('div');
            div.className = 'search-result-item';

            const title = document.createElement('div');
            title.className = 'fw-semibold';
            title.textContent = item.scheme_name;

            const sub = document.createElement('div');
            sub.className = 'text-muted';
            sub.textContent = `Code: ${item.scheme_code} · ${item.plan_type} · ${item.investment_option} · ${item.history_years.toFixed(1)} yrs`;

            div.appendChild(title);
            div.appendChild(sub);
            div.addEventListener('click', () => {
              resultsEl.style.display = 'none';
              onSelect(item);
            });
            resultsEl.appendChild(div);
          });
        }
        resultsEl.style.display = 'block';
      } catch {
        resultsEl.style.display = 'none';
      }
    }, 220);
  });

  document.addEventListener('click', e => {
    if (!inputEl.contains(e.target) && !resultsEl.contains(e.target)) {
      resultsEl.style.display = 'none';
    }
  });
}

/* ── Disclaimer Modal Gate ────────────────────────────────── */
document.addEventListener('DOMContentLoaded', () => {
  applyTheme(getTheme());
  initSidebar();
  initTooltips();

  const modalEl = document.getElementById('disclaimerModal');
  if (modalEl) {
    const ackKey = 'mf_analytics_disclaimer_ack_v1';
    const checkbox    = document.getElementById('disclaimerCheckbox');
    const continueBtn = document.getElementById('disclaimerContinueBtn');
    const bsModal = new bootstrap.Modal(modalEl, { backdrop: 'static', keyboard: false });

    if (checkbox && continueBtn) {
      checkbox.addEventListener('change', () => {
        continueBtn.disabled = !checkbox.checked;
      });
      continueBtn.addEventListener('click', () => {
        if (checkbox.checked) {
          localStorage.setItem(ackKey, 'true');
          bsModal.hide();
        }
      });
    }

    if (localStorage.getItem(ackKey) !== 'true') {
      bsModal.show();
    }

    const footerLink = document.getElementById('openDisclaimerLink');
    if (footerLink) {
      footerLink.addEventListener('click', e => {
        e.preventDefault();
        if (checkbox) {
          checkbox.checked = localStorage.getItem(ackKey) === 'true';
          continueBtn.disabled = !checkbox.checked;
        }
        bsModal.show();
      });
    }
  }

  const themeBtn = document.getElementById('themeToggleBtn');
  if (themeBtn) themeBtn.addEventListener('click', toggleTheme);

  const sidebarToggle = document.getElementById('sidebarToggle');
  if (sidebarToggle) sidebarToggle.addEventListener('click', toggleSidebar);

  const sidebarCollapseBtn = document.getElementById('sidebarCollapseBtn');
  if (sidebarCollapseBtn) sidebarCollapseBtn.addEventListener('click', toggleSidebar);

  // Global disclaimer ticker pause/resume
  const ticker = document.getElementById('globalDisclaimerTicker');
  const tickerBtn = document.getElementById('tickerPauseBtn');
  if (ticker && tickerBtn) {
    tickerBtn.addEventListener('click', () => {
      const isPaused = ticker.classList.toggle('paused');
      tickerBtn.textContent = isPaused ? 'Resume' : 'Pause';
      tickerBtn.setAttribute('aria-pressed', isPaused ? 'true' : 'false');
    });
  }

  // Universal Download PDF for all 14 pages (includes charts, KPIs, info cards & all visible tables)
  const pdfBtn = document.getElementById('globalPdfExportBtn');
  if (pdfBtn) {
    pdfBtn.addEventListener('click', async () => {
      const prevHtml = pdfBtn.innerHTML;
      pdfBtn.disabled = true;
      pdfBtn.textContent = 'Building PDF...';
      try {
        const titleEl = document.querySelector('.page-title');
        const title = titleEl ? titleEl.textContent.trim() : document.title;

        const kpis = [];
        document.querySelectorAll('.kpi-card').forEach(card => {
          if (card.offsetParent === null) return;
          const lbl = card.querySelector('.kpi-label');
          const val = card.querySelector('.kpi-value');
          const sub = card.querySelector('.kpi-sub');
          if (lbl && val) {
            const vTxt = sub && sub.textContent.trim() && sub.textContent.trim() !== '—'
              ? `${val.textContent.trim()} (${sub.textContent.trim()})`
              : val.textContent.trim();
            kpis.push([lbl.textContent.trim(), vTxt]);
          }
        });

        const info_items = [];
        document.querySelectorAll('.info-card').forEach(card => {
          if (card.offsetParent === null) return;
          const lbl = card.querySelector('.info-card-label');
          const val = card.querySelector('.info-card-value, .small');
          if (lbl && val && val.textContent.trim() && val.textContent.trim() !== '—') {
            info_items.push([lbl.textContent.trim(), val.textContent.trim()]);
          }
        });

        const parameters = [];
        document.querySelectorAll('main select, main input[type="date"], main input[type="number"]').forEach(el => {
          if (el.offsetParent === null || !el.value) return;
          const grp = el.closest('[class*="col-"]');
          const lbl = grp ? grp.querySelector('.form-label') : null;
          if (lbl) parameters.push([lbl.textContent.trim(), String(el.value)]);
        });

        const charts = [];
        if (typeof echarts !== 'undefined') {
          const t = ecTheme();
          document.querySelectorAll('main .chart-box').forEach((el, idx) => {
            if (el.offsetParent === null) return;
            const inst = echarts.getInstanceByDom(el);
            if (!inst) return;
            const card = el.closest('.analytics-card');
            const hdr = card ? card.querySelector('.analytics-card-header span') : null;
            const cTitle = hdr ? hdr.textContent.trim() : `Chart ${idx + 1}`;
            try {
              const url = inst.getDataURL({ type: 'png', pixelRatio: 2, backgroundColor: t.bg });
              if (url && url.startsWith('data:image/png')) {
                charts.push([cTitle, url]);
              }
            } catch (e) {}
          });
        }

        const tables = [];
        document.querySelectorAll('main table.table-compact').forEach((t, idx) => {
          if (t.offsetParent === null) return;
          const bodyRows = t.querySelectorAll('tbody tr');
          if (!bodyRows.length) return;
          const card = t.closest('.analytics-card');
          const hdr = card ? card.querySelector('.analytics-card-header span') : null;
          const tTitle = hdr ? hdr.textContent.trim() : `Table ${idx + 1}`;
          const headers = Array.from(t.querySelectorAll('thead th')).map(th => th.textContent.trim());
          const rows = [];
          bodyRows.forEach((tr, rIdx) => {
            if (rIdx < 80) {
              rows.push(Array.from(tr.querySelectorAll('td')).map(td => td.textContent.trim()));
            }
          });
          tables.push({ title: tTitle, headers, rows });
        });

        const notes = [];
        document.querySelectorAll('main .alert-info, main .sim-disclaimer').forEach(el => {
          if (el.offsetParent !== null && el.textContent.trim()) {
            notes.push(el.textContent.trim().replace(/\s+/g, ' '));
          }
        });

        const resp = await fetch('/api/export/page-pdf', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            title,
            subtitle: 'VKR Analysis — Data. Research. Clarity.',
            parameters: parameters.slice(0, 12),
            kpis: kpis.slice(0, 20),
            info_items: info_items.slice(0, 20),
            charts,
            tables,
            notes,
            pri_warning: document.body.textContent.includes('PRI')
          })
        });
        if (!resp.ok) return;
        const blob = await resp.blob();
        const url = URL.createObjectURL(blob);
        const a = document.createElement('a');
        a.href = url;
        a.download = 'vkr_analysis_report.pdf';
        a.click();
        URL.revokeObjectURL(url);
      } finally {
        pdfBtn.disabled = false;
        pdfBtn.innerHTML = prevHtml;
      }
    });
  }
});
