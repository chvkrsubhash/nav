(() => {
  // Render KaTeX equations
  document.addEventListener("DOMContentLoaded", () => {
    if (typeof katex !== "undefined") {
      document.querySelectorAll(".katex-expr").forEach((el) => {
        try {
          katex.render(el.dataset.latex || "", el, { displayMode: true, throwOnError: false });
        } catch (e) {
          el.textContent = el.dataset.latex || "";
        }
      });
    }
  });

  let activeCat = "ALL";
  const searchInput = document.getElementById("flSearch");

  function filterFormulas() {
    const q = (searchInput.value || "").trim().toLowerCase();
    document.querySelectorAll(".formula-card").forEach((card) => {
      const catOk = activeCat === "ALL" || card.dataset.cat === activeCat;
      const textOk = !q || card.dataset.search.includes(q);
      card.style.display = catOk && textOk ? "" : "none";
    });
  }

  searchInput.addEventListener("input", filterFormulas);

  document.querySelectorAll("#flCatPills .formula-cat-pill").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll("#flCatPills .formula-cat-pill").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      activeCat = btn.dataset.cat;
      filterFormulas();
    });
  });

  document.querySelectorAll(".copy-formula-btn").forEach((btn) => {
    btn.addEventListener("click", async () => {
      try {
        await navigator.clipboard.writeText(btn.dataset.formula || "");
        const prev = btn.textContent;
        btn.textContent = "Copied!";
        setTimeout(() => { btn.textContent = prev; }, 1400);
      } catch (e) {}
    });
  });
})();

