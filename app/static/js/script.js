(function () {
  // ── Theme & mode ──────────────────────────────────────────────
  const html = document.documentElement;

  const savedTheme = localStorage.getItem("theme") || "blueprint";
  const savedMode = localStorage.getItem("mode") || "dark";
  html.setAttribute("data-theme", savedTheme);
  html.setAttribute("data-mode", savedMode);

  // Sync theme toggle buttons
  document.querySelectorAll(".theme-btn").forEach((btn) => {
    const isActive = btn.dataset.theme === savedTheme;
    btn.classList.toggle("active", isActive);
    btn.setAttribute("aria-pressed", String(isActive));
  });

  // Mode toggle button label
  const modeBtn = document.getElementById("mode-toggle");
  const updateModeBtnLabel = (mode) => {
    modeBtn.textContent = mode === "dark" ? "☀️" : "🌙";
    modeBtn.setAttribute("aria-label", "Dark mode");
    modeBtn.setAttribute("aria-pressed", String(mode === "dark"));
  };
  updateModeBtnLabel(savedMode);

  document.querySelectorAll(".theme-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      const theme = btn.dataset.theme;
      html.setAttribute("data-theme", theme);
      localStorage.setItem("theme", theme);
      document.querySelectorAll(".theme-btn").forEach((b) => {
        const active = b.dataset.theme === theme;
        b.classList.toggle("active", active);
        b.setAttribute("aria-pressed", String(active));
      });
    });
  });

  modeBtn.addEventListener("click", () => {
    const current = html.getAttribute("data-mode");
    const next = current === "dark" ? "light" : "dark";
    html.setAttribute("data-mode", next);
    localStorage.setItem("mode", next);
    updateModeBtnLabel(next);
  });

  // ── Weight unit toggle ────────────────────────────────────────
  let currentUnit = localStorage.getItem("unit") || "lbs";
  const weightInput = document.getElementById("weight");
  const weightUnitDisplay = document.getElementById("weight-unit-display");

  // The lbs limits are 50 and 500. In kg they are rounded to whole kg, which
  // keeps the step-1 field usable.
  const weightLimits = {
    lbs: { min: 50, max: 500 },
    kg: { min: Math.round(50 / 2.20462), max: Math.round(500 / 2.20462) },
  };
  const applyWeightLimits = (unit) => {
    weightInput.setAttribute("min", weightLimits[unit].min);
    weightInput.setAttribute("max", weightLimits[unit].max);
  };

  // Sync unit display and button states from persisted value
  weightUnitDisplay.textContent = currentUnit;
  applyWeightLimits(currentUnit);
  // The template default is in lbs, so convert it when kg is the saved unit.
  // Firefox restores a reloaded field's value before this runs, so only convert
  // while the field still holds the default. A restored value is already kg.
  if (currentUnit === "kg" && weightInput.value === weightInput.defaultValue) {
    weightInput.value = Math.round(
      parseFloat(weightInput.defaultValue) / 2.20462,
    );
  }
  document.querySelectorAll(".unit-btn").forEach((b) => {
    const active = b.dataset.unit === currentUnit;
    b.classList.toggle("active", active);
    b.setAttribute("aria-pressed", String(active));
  });

  document.querySelectorAll(".unit-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      const newUnit = btn.dataset.unit;
      if (newUnit === currentUnit) return;

      const val = parseFloat(weightInput.value) || 0;
      weightInput.value =
        newUnit === "kg"
          ? Math.round(val / 2.20462)
          : Math.round(val * 2.20462);
      currentUnit = newUnit;
      localStorage.setItem("unit", newUnit);
      weightUnitDisplay.textContent = newUnit;
      applyWeightLimits(newUnit);

      document.querySelectorAll(".unit-btn").forEach((b) => {
        const active = b.dataset.unit === newUnit;
        b.classList.toggle("active", active);
        b.setAttribute("aria-pressed", String(active));
      });
      updateWeightTrack();
    });
  });

  // ── Gauge track updates ───────────────────────────────────────
  const updateWeightTrack = () => {
    const val = parseFloat(weightInput.value) || 0;
    const max = currentUnit === "lbs" ? 400 : 180;
    document.getElementById("weight-track").style.width =
      Math.min(100, (val / max) * 100) + "%";
  };

  const ageInput = document.getElementById("age");
  const updateAgeTrack = () => {
    const val = parseFloat(ageInput.value) || 0;
    document.getElementById("age-track").style.width =
      Math.min(100, ((val - 18) / 80) * 100) + "%";
  };

  const drinksInput = document.getElementById("current-drinks");
  const updateDrinksTrack = () => {
    const val = parseFloat(drinksInput.value) || 0;
    document.getElementById("drinks-track").style.width =
      Math.min(100, (val / 20) * 100) + "%";
  };

  weightInput.addEventListener("input", updateWeightTrack);
  ageInput.addEventListener("input", updateAgeTrack);
  drinksInput.addEventListener("input", updateDrinksTrack);

  // Initialize tracks
  updateWeightTrack();
  updateAgeTrack();
  updateDrinksTrack();

  // ── BAC form submission ───────────────────────────────────────
  document.getElementById("bac-form").addEventListener("submit", function (e) {
    e.preventDefault();

    let weight = parseFloat(weightInput.value);
    if (currentUnit === "lbs") weight = weight / 2.20462;

    const gender = document.querySelector('input[name="gender"]:checked').value;
    const currentDrinks = parseInt(drinksInput.value, 10);

    fetch("/api/calculate", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ weight, gender, current_drinks: currentDrinks }),
    })
      .then((r) => r.json())
      .then((data) => {
        const result = document.getElementById("result");
        const primary = document.getElementById("drinks-to-target");
        const secondary = document.getElementById("time-to-sober");

        if (data.error) {
          primary.textContent = "Error: " + data.error;
          secondary.textContent = "";
        } else {
          primary.innerHTML =
            data.drinks_to_reach_target > 0
              ? `Slam about <strong>${data.drinks_to_reach_target}</strong> more to get legendary.`
              : `Bro, you're already there. Send it.`;
          secondary.innerHTML =
            data.time_to_sober > 0
              ? `You're seeing double for about <strong>${data.time_to_sober}</strong> more hours.`
              : `You're sober. Time to change that.`;
        }
        result.hidden = false;
        result.scrollIntoView({ behavior: "smooth", block: "nearest" });
      })
      .catch(() => {
        const result = document.getElementById("result");
        document.getElementById("drinks-to-target").textContent =
          "Something broke. Try again.";
        result.hidden = false;
      });
  });
})();
