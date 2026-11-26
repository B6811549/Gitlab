/* ENG29 2121 · Lab 04 — UI behaviour and chart rendering.
   Charts draw the arrays produced by ngspice; no values are invented here. */

(function () {
  "use strict";

  const SVG_NS = "http://www.w3.org/2000/svg";
  const COLORS = { teal: "#0a7268", amber: "#a05a2c", navy: "#0f3355", violet: "#7c3aed" };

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

    const hasRight = config.series.some(function (series) { return series.axis === "right"; });
    const leftSeries = config.series.filter(function (series) { return series.axis !== "right"; });
    const rightSeries = config.series.filter(function (series) { return series.axis === "right"; });

    function domain(seriesList) {
      let min = Infinity;
      let max = -Infinity;
      seriesList.forEach(function (series) {
        series.values.forEach(function (value) {
          if (value === null || !isFinite(value)) return;
          if (value < min) min = value;
          if (value > max) max = value;
        });
      });
      if (!isFinite(min) || !isFinite(max)) return { min: 0, max: 1 };
      if (min === max) {
        min -= 1;
        max += 1;
      }
      const pad = (max - min) * 0.08;
      return { min: min - pad, max: max + pad };
    }

    function render() {
      const width = container.clientWidth;
      const height = container.clientHeight || 190;
      if (!width || !height) return;
      container.querySelectorAll("svg").forEach(function (node) { node.remove(); });

      const margin = { top: 12, right: hasRight ? 52 : 16, bottom: 34, left: 52 };
      const plotWidth = Math.max(width - margin.left - margin.right, 40);
      const plotHeight = Math.max(height - margin.top - margin.bottom, 40);

      const xs = config.x.values;
      if (!xs || xs.length < 2) return;
      const xMin = Math.min.apply(null, xs);
      const xMax = Math.max.apply(null, xs);
      if (!(xMax > xMin)) return;

      const leftDomain = domain(leftSeries.length ? leftSeries : config.series);
      const rightDomain = hasRight ? domain(rightSeries) : null;

      const logX = Boolean(config.x.log);
      function xScale(value) {
        if (logX) {
          return margin.left + ((Math.log10(value) - Math.log10(xMin)) /
            (Math.log10(xMax) - Math.log10(xMin))) * plotWidth;
        }
        return margin.left + ((value - xMin) / (xMax - xMin)) * plotWidth;
      }
      function yScale(value, axis) {
        const range = axis === "right" && rightDomain ? rightDomain : leftDomain;
        return margin.top + plotHeight - ((value - range.min) / (range.max - range.min)) * plotHeight;
      }

      const svg = svgEl("svg", { width: width, height: height, role: "img" });
      svg.setAttribute("aria-label", config.x.label + " versus " + config.y.label);

      linearTicks(leftDomain.min, leftDomain.max, 5).forEach(function (tick) {
        const y = yScale(tick, "left");
        svg.appendChild(svgEl("line", {
          x1: margin.left, x2: margin.left + plotWidth, y1: y, y2: y, class: "grid-line",
        }));
        const label = svgEl("text", {
          x: margin.left - 8, y: y + 3.5, "text-anchor": "end", class: "tick-label",
        });
        label.textContent = config.y.format(tick);
        svg.appendChild(label);
      });

      if (rightDomain) {
        linearTicks(rightDomain.min, rightDomain.max, 5).forEach(function (tick) {
          const y = yScale(tick, "right");
          const label = svgEl("text", {
            x: margin.left + plotWidth + 8, y: y + 3.5, "text-anchor": "start", class: "tick-label",
          });
          label.textContent = config.y2.format(tick);
          svg.appendChild(label);
        });
      }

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
          x: x, y: margin.top + plotHeight + 15, "text-anchor": "middle", class: "tick-label",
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
      if (rightDomain) {
        svg.appendChild(svgEl("line", {
          x1: margin.left + plotWidth, x2: margin.left + plotWidth,
          y1: margin.top, y2: margin.top + plotHeight, class: "axis-line",
        }));
      }

      const xTitle = svgEl("text", {
        x: margin.left + plotWidth / 2, y: height - 2, "text-anchor": "middle", class: "axis-title",
      });
      xTitle.textContent = config.x.label;
      svg.appendChild(xTitle);

      const yTitle = svgEl("text", {
        x: 10, y: margin.top + plotHeight / 2, "text-anchor": "middle",
        class: "axis-title", transform: "rotate(-90 10 " + (margin.top + plotHeight / 2) + ")",
      });
      yTitle.textContent = config.y.label;
      svg.appendChild(yTitle);

      if (rightDomain) {
        const yRightTitle = svgEl("text", {
          x: width - 12, y: margin.top + plotHeight / 2, "text-anchor": "middle",
          class: "axis-title", transform: "rotate(90 " + (width - 12) + " " + (margin.top + plotHeight / 2) + ")",
        });
        yRightTitle.textContent = config.y2.label;
        svg.appendChild(yRightTitle);
      }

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
          const py = yScale(value, series.axis);
          path += (started ? "L" : "M") + px.toFixed(2) + " " + py.toFixed(2) + " ";
          started = true;
        });
        if (!path) return;
        svg.appendChild(svgEl("path", {
          d: path, class: "series-line", stroke: series.color, "clip-path": "url(#" + clipId + ")",
          "stroke-dasharray": series.dashed ? "5 4" : "",
        }));
      });

      if (config.marker && config.marker.x >= xMin && config.marker.x <= xMax) {
        const markerX = xScale(config.marker.x);
        svg.appendChild(svgEl("line", {
          x1: markerX, x2: markerX, y1: margin.top, y2: margin.top + plotHeight,
          class: "marker-line",
        }));
        if (isFinite(config.marker.yLeft)) {
          svg.appendChild(svgEl("circle", {
            cx: markerX, cy: yScale(config.marker.yLeft, "left"), r: 3.4,
            fill: COLORS.teal, stroke: "#fff", "stroke-width": 1.4,
          }));
        }
        if (isFinite(config.marker.yRight) && rightDomain) {
          svg.appendChild(svgEl("circle", {
            cx: markerX, cy: yScale(config.marker.yRight, "right"), r: 3.4,
            fill: COLORS.amber, stroke: "#fff", "stroke-width": 1.4,
          }));
        }
        const markerLabel = svgEl("text", {
          x: Math.min(Math.max(markerX + 5, margin.left + 3), margin.left + plotWidth - 48),
          y: margin.top + 10, class: "marker-label",
        });
        markerLabel.textContent = config.marker.label;
        svg.appendChild(markerLabel);
      }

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
          const py = yScale(valueAtIndex, series.axis);
          dot.setAttribute("cx", snapX);
          dot.setAttribute("cy", py);
          dot.setAttribute("opacity", 1);
          if (topY === null) topY = py;
          const formatter = series.tooltip || config.y.tooltip;
          html += "<div>" + series.name + " · " + formatter(valueAtIndex) + "</div>";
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

  if (sim && sim.ac) {
    const acNode = document.getElementById("chart-ac");
    if (acNode) {
      createChart(acNode, {
        x: { values: sim.ac.freq_hz, log: true, label: "Frequency (Hz)", format: formatTickFrequency, tooltip: formatFrequency },
        y: { label: "Gain (dB)", format: function (v) { return trimNumber(v, 0); }, tooltip: function (v) { return trimNumber(v, 2) + " dB"; } },
        y2: { label: "Phase (°)", format: function (v) { return trimNumber(v, 0) + "°"; } },
        series: [
          { name: "Gain |Av| (dB)", values: sim.ac.gain_db, color: COLORS.teal },
          { name: "Phase (°)", values: sim.ac.phase_deg, color: COLORS.amber, axis: "right", dashed: true, tooltip: function (v) { return trimNumber(v, 1) + "°"; } },
        ],
        marker: {
          x: sim.ac.marker.freq_hz,
          yLeft: sim.ac.marker.gain_db,
          yRight: sim.ac.marker.phase_deg,
          label: "f = 1 kHz",
        },
      });
    }
  }

  if (sim && sim.tran) {
    const tranNode = document.getElementById("chart-tran");
    if (tranNode) {
      createChart(tranNode, {
        x: { values: sim.tran.t_ms, log: false, label: "Time (ms)", format: function (v) { return trimNumber(v, 2); }, tooltip: function (v) { return trimNumber(v, 3) + " ms"; } },
        y: { label: "Voltage (mV)", format: function (v) { return trimNumber(v, 1); }, tooltip: function (v) { return trimNumber(v, 2) + " mV"; } },
        series: [
          { name: "Vin", values: sim.tran.vin_mv, color: COLORS.teal },
          { name: "Vout (AC)", values: sim.tran.vout_ac_mv, color: COLORS.amber, dashed: true },
        ],
      });
    }
  }

  /* ---------------------------------------------------------------- result tabs */

  function activateResultTab(name, scroll) {
    document.querySelectorAll("[data-result-tab]").forEach(function (button) {
      const active = button.dataset.resultTab === name;
      button.classList.toggle("active", active);
      button.setAttribute("aria-selected", active ? "true" : "false");
    });
    document.querySelectorAll("[data-result-card]").forEach(function (card) {
      card.classList.toggle("is-focus", card.dataset.resultCard === name);
    });
    if (scroll) {
      const target = document.querySelector('[data-result-card="' + name + '"]');
      if (target) target.scrollIntoView({ behavior: "smooth", block: "nearest" });
    }
    const card = document.querySelector('[data-result-card="' + name + '"]');
    if (card) {
      card.querySelectorAll(".chart").forEach(function (chart) {
        if (typeof chart._chartRender === "function") {
          requestAnimationFrame(function () { chart._chartRender(); });
        }
      });
    }
  }

  document.querySelectorAll("[data-result-tab]").forEach(function (button) {
    button.addEventListener("click", function () {
      activateResultTab(button.dataset.resultTab, true);
    });
  });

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

  /* ---------------------------------------------------------------- overlays */

  document.querySelectorAll("[data-overlay]").forEach(function (toggle) {
    toggle.addEventListener("change", function () {
      const group = toggle.dataset.overlay === "dc" ? ".anno-dc" : ".anno-ac";
      document.querySelectorAll(group).forEach(function (node) {
        node.classList.toggle("is-hidden", !toggle.checked);
      });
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

  /* ---------------------------------------------------------------- sliders */

  document.querySelectorAll("[data-slider]").forEach(function (slider) {
    const key = slider.dataset.slider;
    const input = document.querySelector('input[name="' + key + '"]');
    if (!input) return;
    const readout = document.querySelector('[data-slider-readout="' + key + '"]');
    const logMin = parseFloat(slider.dataset.logMin);
    const logMax = parseFloat(slider.dataset.logMax);
    const isLog = isFinite(logMin) && isFinite(logMax);
    let syncing = false;

    function toPosition(value) {
      if (!isLog) return value;
      const clamped = Math.min(Math.max(value, logMin), logMax);
      return (Math.log10(clamped / logMin) / Math.log10(logMax / logMin)) * 1000;
    }

    function fromPosition(position) {
      if (!isLog) return position;
      return logMin * Math.pow(logMax / logMin, position / 1000);
    }

    function paintReadout(value) {
      if (!readout) return;
      readout.textContent = isLog ? formatFrequency(value) : String(trimNumber(value, 2));
    }

    function syncSlider() {
      const value = parseFloat(input.value);
      if (!isFinite(value)) return;
      syncing = true;
      slider.value = String(toPosition(value));
      paintReadout(value);
      syncing = false;
    }

    slider.addEventListener("input", function () {
      if (syncing) return;
      const value = fromPosition(parseFloat(slider.value));
      input.value = String(Number(value.toFixed(isLog ? 2 : 2)));
      paintReadout(parseFloat(input.value));
      input.dispatchEvent(new Event("input", { bubbles: true }));
    });

    input.addEventListener("input", syncSlider);
    input.addEventListener("change", syncSlider);
    syncSlider();
  });

  /* ---------------------------------------------------------------- bias switch */

  const biasSwitch = document.querySelector("[data-bias-switch]");
  if (biasSwitch) {
    biasSwitch.addEventListener("change", function () {
      if (biasSwitch.value !== "divider") {
        window.location.href = "/bias?mode=" + encodeURIComponent(biasSwitch.value);
      }
    });
  }

  /* ---------------------------------------------------------------- download helpers */

  function download(filename, content, type) {
    const blob = new Blob([content], { type: type || "application/octet-stream" });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = filename;
    document.body.appendChild(link);
    link.click();
    link.remove();
    URL.revokeObjectURL(url);
  }

  function formSnapshot() {
    const values = {};
    document.querySelectorAll("#sim-form input[name], #sim-form select[name], .bias-form:not([hidden]) input[name]").forEach(function (input) {
      values[input.name] = input.value;
    });
    return values;
  }

  const saveButton = document.getElementById("save-project");
  if (saveButton) {
    saveButton.addEventListener("click", function () {
      const payload = {
        saved_at: new Date().toISOString(),
        page: window.location.pathname,
        inputs: formSnapshot(),
        status: (document.querySelector("[data-status]") || {}).textContent || "—",
        provenance: Array.prototype.map.call(document.querySelectorAll(".provenance-line"), function (node) {
          return node.innerText.replace(/\s+/g, " ").trim();
        }),
        data: sim || null,
      };
      download("lab04-project.json", JSON.stringify(payload, null, 2), "application/json");
      saveButton.classList.add("saved");
      const original = saveButton.innerHTML;
      saveButton.textContent = "Saved ✓";
      window.setTimeout(function () {
        saveButton.innerHTML = original;
        saveButton.classList.remove("saved");
      }, 1400);
    });
  }

  const exportButton = document.getElementById("export-csv");
  if (exportButton && sim) {
    exportButton.addEventListener("click", function () {
      const lines = ["# ENG29 2121 Lab 04 export", "# Generated " + new Date().toISOString()];
      if (sim.dc) {
        lines.push("", "# DC operating point");
        lines.push("quantity,value,unit");
        lines.push("VB," + sim.dc.vb + ",V");
        lines.push("VE," + sim.dc.ve + ",V");
        lines.push("VC," + sim.dc.vc + ",V");
        lines.push("VCE," + sim.dc.vce + ",V");
        lines.push("IC," + sim.dc.ic_ma + ",mA");
        lines.push("region," + sim.dc.region + ",");
      }
      if (sim.ac) {
        lines.push("", "# AC sweep", "freq_hz,gain_db,phase_deg");
        sim.ac.freq_hz.forEach(function (freq, index) {
          lines.push(freq + "," + sim.ac.gain_db[index] + "," + sim.ac.phase_deg[index]);
        });
      }
      if (sim.tran) {
        lines.push("", "# Transient", "time_ms,vin_mv,vout_mv,vout_ac_mv");
        sim.tran.t_ms.forEach(function (time, index) {
          lines.push(time + "," + sim.tran.vin_mv[index] + "," + sim.tran.vout_mv[index] + "," + sim.tran.vout_ac_mv[index]);
        });
      }
      download("lab04-results.csv", lines.join("\n"), "text/csv");
    });
  }

  /* ---------------------------------------------------------------- lab switcher */

  const labSwitcher = document.getElementById("lab-switcher");
  if (labSwitcher) {
    labSwitcher.addEventListener("change", function () {
      window.location.href = labSwitcher.value;
    });
  }

  /* ---------------------------------------------------------------- validation jump */

  const simForm = document.getElementById("sim-form");
  if (simForm && simForm.dataset.validate === "1") {
    const panel = document.getElementById("validation");
    if (panel) {
      requestAnimationFrame(function () {
        panel.scrollIntoView({ behavior: "smooth", block: "center" });
      });
    }
  }

  /* ---------------------------------------------------------------- submit state */

  document.querySelectorAll("form").forEach(function (form) {
    form.addEventListener("submit", function () {
      const button = form.querySelector(".run-button");
      if (!button) return;
      button.disabled = true;
      button.textContent = form.classList.contains("bias-form")
        ? "Calculating…"
        : "Running 3 analyses…";
      const status = document.querySelector("[data-status]");
      if (status && !form.classList.contains("bias-form")) {
        status.className = "status-pill";
        status.textContent = "Running…";
      }
    });
  });
})();
