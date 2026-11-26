/* ENG29 2121 · Lab 04 — UI behaviour and chart rendering.
   Charts draw the arrays produced by ngspice; no values are invented here. */

(function () {
  "use strict";

  const SVG_NS = "http://www.w3.org/2000/svg";
  const COLORS = { teal: "#0a7268", amber: "#a05a2c", navy: "#0f3355" };

  /* ---------------------------------------------------------------- utils */

  function svgEl(name, attrs) {
    const node = document.createElementNS(SVG_NS, name);
    if (attrs) {
      Object.keys(attrs).forEach(function (key) {
        node.setAttribute(key, attrs[key]);
      });
    }
    return node;
  }

  function trimNumber(value, digits) {
    const fixed = Number(value).toFixed(digits);
    return fixed.replace(/\.0+$/, "").replace(/(\.\d*?)0+$/, "$1");
  }

  function formatFrequency(value) {
    const number = Number(value);
    if (!isFinite(number)) return "—";
    if (number >= 1e9) return trimNumber(number / 1e9, 2) + " GHz";
    if (number >= 1e6) return trimNumber(number / 1e6, 2) + " MHz";
    if (number >= 1e3) return trimNumber(number / 1e3, 2) + " kHz";
    return trimNumber(number, 2) + " Hz";
  }

  function formatTickFrequency(value) {
    if (value >= 1e9) return trimNumber(value / 1e9, 1) + "G";
    if (value >= 1e6) return trimNumber(value / 1e6, 1) + "M";
    if (value >= 1e3) return trimNumber(value / 1e3, 1) + "k";
    return trimNumber(value, 1);
  }

  function niceStep(span, targetCount) {
    const raw = span / Math.max(targetCount, 1);
    if (!isFinite(raw) || raw <= 0) return 1;
    const magnitude = Math.pow(10, Math.floor(Math.log10(raw)));
    const normalized = raw / magnitude;
    let step;
    if (normalized <= 1) step = 1;
    else if (normalized <= 2) step = 2;
    else if (normalized <= 5) step = 5;
    else step = 10;
    return step * magnitude;
  }

  function linearTicks(min, max, count) {
    const step = niceStep(max - min, count);
    const ticks = [];
    let value = Math.ceil(min / step) * step;
    for (let guard = 0; value <= max + step * 0.001 && guard < 100; guard += 1) {
      ticks.push(value);
      value += step;
    }
    return ticks;
  }

  function logTicks(min, max) {
    const ticks = [];
    const startExp = Math.floor(Math.log10(min));
    const endExp = Math.ceil(Math.log10(max));
    const decades = endExp - startExp;
    const multipliers = decades <= 3 ? [1, 2, 5] : [1];
    for (let exp = startExp; exp <= endExp; exp += 1) {
      multipliers.forEach(function (multiplier) {
        const value = multiplier * Math.pow(10, exp);
        if (value >= min * 0.999 && value <= max * 1.001) ticks.push(value);
      });
    }
    return ticks;
  }

  function nearestIndex(values, target) {
    if (!values.length) return 0;
    let low = 0;
    let high = values.length - 1;
    while (high - low > 1) {
      const middle = (low + high) >> 1;
      if (values[middle] < target) low = middle;
      else high = middle;
    }
    return Math.abs(values[low] - target) <= Math.abs(values[high] - target) ? low : high;
  }

  /* ---------------------------------------------------------------- chart */

  function createChart(container, config) {
    const tooltip = document.createElement("div");
    tooltip.className = "chart-tooltip";
    container.appendChild(tooltip);

    const legend = document.createElement("div");
    legend.className = "chart-legend";
    config.series.forEach(function (series) {
      const item = document.createElement("span");
      const swatch = document.createElement("i");
      swatch.style.background = series.color;
      item.appendChild(swatch);
      item.appendChild(document.createTextNode(series.name));
      legend.appendChild(item);
    });
    container.parentNode.insertBefore(legend, container.nextSibling);

    let geometry = null;

    function render() {
      const width = container.clientWidth;
      const height = container.clientHeight || 250;
      if (!width || !height) return;
      container.querySelectorAll("svg").forEach(function (node) { node.remove(); });

      const margin = { top: 12, right: 16, bottom: 38, left: 58 };
      const plotWidth = Math.max(width - margin.left - margin.right, 40);
      const plotHeight = Math.max(height - margin.top - margin.bottom, 40);

      const xs = config.x.values;
      if (!xs || xs.length < 2) return;
      const xMin = Math.min.apply(null, xs);
      const xMax = Math.max.apply(null, xs);
      if (!(xMax > xMin)) return;

      let yMin = Infinity;
      let yMax = -Infinity;
      config.series.forEach(function (series) {
        series.values.forEach(function (value) {
          if (value === null || !isFinite(value)) return;
          if (value < yMin) yMin = value;
          if (value > yMax) yMax = value;
        });
      });
      if (!isFinite(yMin) || !isFinite(yMax)) return;
      if (yMin === yMax) {
        yMin -= 1;
        yMax += 1;
      }
      const pad = (yMax - yMin) * 0.08;
      yMin -= pad;
      yMax += pad;

      const logX = Boolean(config.x.log);
      function xScale(value) {
        if (logX) {
          return margin.left + ((Math.log10(value) - Math.log10(xMin)) /
            (Math.log10(xMax) - Math.log10(xMin))) * plotWidth;
        }
        return margin.left + ((value - xMin) / (xMax - xMin)) * plotWidth;
      }
      function yScale(value) {
        return margin.top + plotHeight - ((value - yMin) / (yMax - yMin)) * plotHeight;
      }

      const svg = svgEl("svg", { width: width, height: height, role: "img" });
      svg.setAttribute("aria-label", config.x.label + " versus " + config.y.label);

      const yTicks = linearTicks(yMin, yMax, 5);
      yTicks.forEach(function (tick) {
        const y = yScale(tick);
        svg.appendChild(svgEl("line", {
          x1: margin.left, x2: margin.left + plotWidth, y1: y, y2: y, class: "grid-line",
        }));
        const label = svgEl("text", {
          x: margin.left - 8, y: y + 3.5, "text-anchor": "end", class: "tick-label",
        });
        label.textContent = config.y.format(tick);
        svg.appendChild(label);
      });

      const xTicks = logX ? logTicks(xMin, xMax) : linearTicks(xMin, xMax, 6);
      const visibleTicks = xTicks.filter(function (tick, index) {
        if (xTicks.length <= 8 || width >= 560) return true;
        return index % 2 === 0 || index === xTicks.length - 1;
      });
      visibleTicks.forEach(function (tick) {
        const x = xScale(tick);
        if (x < margin.left - 1 || x > margin.left + plotWidth + 1) return;
        svg.appendChild(svgEl("line", {
          x1: x, x2: x, y1: margin.top, y2: margin.top + plotHeight, class: "grid-line",
        }));
        const label = svgEl("text", {
          x: x, y: margin.top + plotHeight + 16, "text-anchor": "middle", class: "tick-label",
        });
        label.textContent = logX ? formatTickFrequency(tick) : config.x.format(tick);
        svg.appendChild(label);
      });

      svg.appendChild(svgEl("line", {
        x1: margin.left, x2: margin.left + plotWidth,
        y1: margin.top + plotHeight, y2: margin.top + plotHeight, class: "axis-line",
      }));
      svg.appendChild(svgEl("line", {
        x1: margin.left, x2: margin.left,
        y1: margin.top, y2: margin.top + plotHeight, class: "axis-line",
      }));

      const xTitle = svgEl("text", {
        x: margin.left + plotWidth / 2, y: height - 4, "text-anchor": "middle", class: "axis-title",
      });
      xTitle.textContent = config.x.label;
      svg.appendChild(xTitle);

      const yTitle = svgEl("text", {
        x: 12, y: margin.top + plotHeight / 2, "text-anchor": "middle",
        class: "axis-title", transform: "rotate(-90 12 " + (margin.top + plotHeight / 2) + ")",
      });
      yTitle.textContent = config.y.label;
      svg.appendChild(yTitle);

      const clipId = "clip-" + Math.random().toString(36).slice(2, 9);
      const defs = svgEl("defs");
      const clip = svgEl("clipPath", { id: clipId });
      clip.appendChild(svgEl("rect", {
        x: margin.left, y: margin.top, width: plotWidth, height: plotHeight,
      }));
      defs.appendChild(clip);
      svg.appendChild(defs);

      config.series.forEach(function (series) {
        let path = "";
        let started = false;
        series.values.forEach(function (value, index) {
          if (value === null || !isFinite(value)) {
            started = false;
            return;
          }
          const px = xScale(xs[index]);
          const py = yScale(value);
          path += (started ? "L" : "M") + px.toFixed(2) + " " + py.toFixed(2) + " ";
          started = true;
        });
        if (!path) return;
        svg.appendChild(svgEl("path", {
          d: path, class: "series-line", stroke: series.color, "clip-path": "url(#" + clipId + ")",
        }));
      });

      const crosshair = svgEl("line", {
        x1: 0, x2: 0, y1: margin.top, y2: margin.top + plotHeight,
        class: "crosshair", opacity: 0,
      });
      svg.appendChild(crosshair);
      const dots = config.series.map(function (series) {
        const dot = svgEl("circle", { r: 4, class: "focus-dot", fill: series.color, opacity: 0 });
        svg.appendChild(dot);
        return dot;
      });

      const overlay = svgEl("rect", {
        x: margin.left, y: margin.top, width: plotWidth, height: plotHeight,
        fill: "transparent", style: "cursor:crosshair",
      });
      svg.appendChild(overlay);

      function hideFocus() {
        crosshair.setAttribute("opacity", 0);
        dots.forEach(function (dot) { dot.setAttribute("opacity", 0); });
        tooltip.classList.remove("visible");
      }

      function showFocus(event) {
        const rect = svg.getBoundingClientRect();
        const px = Math.min(Math.max(event.clientX - rect.left, margin.left), margin.left + plotWidth);
        let value;
        if (logX) {
          const ratio = (px - margin.left) / plotWidth;
          value = Math.pow(10, Math.log10(xMin) + ratio * (Math.log10(xMax) - Math.log10(xMin)));
        } else {
          value = xMin + ((px - margin.left) / plotWidth) * (xMax - xMin);
        }
        const index = nearestIndex(xs, value);
        const snapX = xScale(xs[index]);
        crosshair.setAttribute("x1", snapX);
        crosshair.setAttribute("x2", snapX);
        crosshair.setAttribute("opacity", 0.7);

        let html = "<div>" + config.x.tooltip(xs[index]) + "</div>";
        let topY = null;
        config.series.forEach(function (series, seriesIndex) {
          const valueAtIndex = series.values[index];
          const dot = dots[seriesIndex];
          if (valueAtIndex === null || !isFinite(valueAtIndex)) {
            dot.setAttribute("opacity", 0);
            return;
          }
          const py = yScale(valueAtIndex);
          dot.setAttribute("cx", snapX);
          dot.setAttribute("cy", py);
          dot.setAttribute("opacity", 1);
          if (topY === null) topY = py;
          html += "<div>" + series.name + " · " + config.y.tooltip(valueAtIndex) + "</div>";
        });
        tooltip.innerHTML = html;
        tooltip.style.left = Math.min(Math.max(snapX, 70), width - 70) + "px";
        tooltip.style.top = (topY === null ? margin.top + 20 : topY) + "px";
        tooltip.classList.add("visible");
      }

      overlay.addEventListener("mousemove", showFocus);
      overlay.addEventListener("mouseleave", hideFocus);
      overlay.addEventListener("touchstart", function (event) {
        if (event.touches.length) showFocus(event.touches[0]);
      }, { passive: true });
      overlay.addEventListener("touchmove", function (event) {
        if (event.touches.length) showFocus(event.touches[0]);
      }, { passive: true });
      overlay.addEventListener("touchend", hideFocus);

      container.appendChild(svg);
      geometry = { width: width, height: height };
    }

    container._chartRender = render;
    if (typeof ResizeObserver !== "undefined") {
      const observer = new ResizeObserver(function () { render(); });
      observer.observe(container);
    }
    window.addEventListener("resize", render);
    render();
  }

  /* ---------------------------------------------------------------- charts init */

  const dataNode = document.getElementById("sim-data");
  const sim = dataNode ? JSON.parse(dataNode.textContent) : null;

  if (sim && sim.mode === "ac") {
    const magNode = document.getElementById("chart-ac-mag");
    const phaseNode = document.getElementById("chart-ac-phase");
    if (magNode) {
      createChart(magNode, {
        x: { values: sim.freq_hz, log: true, label: "Frequency (Hz)", format: formatTickFrequency, tooltip: formatFrequency },
        y: { label: "Gain (dB)", format: function (v) { return trimNumber(v, 1); }, tooltip: function (v) { return trimNumber(v, 2) + " dB"; } },
        series: [{ name: "|Vout / Vin|", values: sim.gain_db, color: COLORS.teal }],
      });
    }
    if (phaseNode) {
      createChart(phaseNode, {
        x: { values: sim.freq_hz, log: true, label: "Frequency (Hz)", format: formatTickFrequency, tooltip: formatFrequency },
        y: { label: "Phase (degrees)", format: function (v) { return trimNumber(v, 0) + "°"; }, tooltip: function (v) { return trimNumber(v, 1) + "°"; } },
        series: [{ name: "∠(Vout / Vin)", values: sim.phase_deg, color: COLORS.amber }],
      });
    }
  }

  if (sim && sim.mode === "tran") {
    const tranNode = document.getElementById("chart-tran");
    if (tranNode) {
      createChart(tranNode, {
        x: { values: sim.t_ms, log: false, label: "Time (ms)", format: function (v) { return trimNumber(v, 2); }, tooltip: function (v) { return trimNumber(v, 3) + " ms"; } },
        y: { label: "Voltage (mV)", format: function (v) { return trimNumber(v, 1); }, tooltip: function (v) { return trimNumber(v, 2) + " mV"; } },
        series: [
          { name: "Vin", values: sim.vin_mv, color: COLORS.teal },
          { name: "Vout (AC)", values: sim.vout_ac_mv, color: COLORS.amber },
        ],
      });
    }
  }

  /* ---------------------------------------------------------------- tabs */

  function activateTab(name) {
    document.querySelectorAll(".tabs [data-tab]").forEach(function (button) {
      const active = button.dataset.tab === name;
      button.classList.toggle("active", active);
      button.setAttribute("aria-selected", active ? "true" : "false");
    });
    document.querySelectorAll("[data-panel]").forEach(function (panel) {
      const active = panel.dataset.panel === name;
      panel.hidden = !active;
      if (active) {
        panel.querySelectorAll(".chart").forEach(function (chart) {
          if (typeof chart._chartRender === "function") {
            requestAnimationFrame(function () { chart._chartRender(); });
          }
        });
      }
    });
  }

  document.querySelectorAll(".tabs [data-tab]").forEach(function (button) {
    button.addEventListener("click", function () {
      const radio = document.querySelector('input[name="mode"][value="' + button.dataset.tab + '"]');
      if (radio) radio.checked = true;
      markMode(button.dataset.tab);
      activateTab(button.dataset.tab);
    });
  });

  document.querySelectorAll("[data-mode]").forEach(function (radio) {
    radio.addEventListener("change", function () {
      markMode(radio.dataset.mode);
      activateTab(radio.dataset.mode);
    });
  });

  /* ---------------------------------------------------------------- bias tabs */

  function activateBiasTab(name) {
    document.querySelectorAll("[data-bias-tab]").forEach(function (button) {
      const active = button.dataset.biasTab === name;
      button.classList.toggle("active", active);
      button.setAttribute("aria-selected", active ? "true" : "false");
    });
    document.querySelectorAll("[data-bias-form]").forEach(function (form) {
      form.hidden = form.dataset.biasForm !== name;
    });
  }

  document.querySelectorAll("[data-bias-tab]").forEach(function (button) {
    button.addEventListener("click", function () { activateBiasTab(button.dataset.biasTab); });
  });

  /* ---------------------------------------------------------------- value strip */

  const units = {
    vcc: " V",
    r1: " kΩ",
    r2: " kΩ",
    rc: " kΩ",
    re: " kΩ",
    rl: " kΩ",
    cin: " µF",
    cout: " µF",
  };

  const bound = document.querySelectorAll("[data-bind]");
  if (bound.length) {
    const read = function (name) {
      const input = document.querySelector('input[name="' + name + '"]');
      return input ? input.value.trim() : "";
    };
    const update = function () {
      Object.keys(units).forEach(function (key) {
        const text = read(key);
        document.querySelectorAll('[data-bind="' + key + '"]').forEach(function (target) {
          target.textContent = text ? text + units[key] : "—";
        });
      });
      const amplitude = read("amp_mv");
      const frequency = read("freq_hz");
      document.querySelectorAll('[data-bind="amp_mv"]').forEach(function (target) {
        target.textContent = amplitude || "—";
      });
      document.querySelectorAll('[data-bind="freq_hz"]').forEach(function (target) {
        target.textContent = frequency ? formatFrequency(frequency) : "—";
      });
    };
    document.querySelectorAll("[data-live]").forEach(function (input) {
      input.addEventListener("input", update);
    });
    update();
  }

  /* ---------------------------------------------------------------- circuit view */

  function activateView(name) {
    document.querySelectorAll("[data-view]").forEach(function (button) {
      const active = button.dataset.view === name;
      button.classList.toggle("active", active);
      button.setAttribute("aria-selected", active ? "true" : "false");
    });
    document.querySelectorAll("[data-view-panel]").forEach(function (panel) {
      panel.hidden = panel.dataset.viewPanel !== name;
    });
  }

  document.querySelectorAll("[data-view]").forEach(function (button) {
    button.addEventListener("click", function () { activateView(button.dataset.view); });
  });

  /* ---------------------------------------------------------------- mode rows */

  function markMode(name) {
    document.querySelectorAll(".mode-row").forEach(function (row) {
      const radio = row.querySelector('input[name="mode"]');
      row.classList.toggle("current", Boolean(radio && radio.value === name));
    });
    const label = document.querySelector("[data-mode-label]");
    if (label) label.textContent = name === "tran" ? "TRANSIENT" : name.toUpperCase();
  }

  /* ---------------------------------------------------------------- submit state */

  document.querySelectorAll("form").forEach(function (form) {
    form.addEventListener("submit", function () {
      const button = form.querySelector(".run-button");
      if (!button) return;
      button.disabled = true;
      button.textContent = form.classList.contains("bias-form")
        ? "Calculating…"
        : "Running ngspice…";
      const status = document.querySelector("[data-status]");
      if (status && !form.classList.contains("bias-form")) {
        status.className = "status-pill";
        status.textContent = "Running…";
      }
    });
  });
})();
