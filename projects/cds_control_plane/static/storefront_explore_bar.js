(function () {
  if (window.__CDS_EXPLORE_BAR_MOUNTED__) return;
  window.__CDS_EXPLORE_BAR_MOUNTED__ = true;

  const PERSONA_LENSES = [
    {
      id: "ciso",
      label: "🛡️ I'm a CISO / InfoSec",
      query: "purview",
      headline: "CISO Lens: Microsoft Purview Gate Manager & Zero-PII Execution",
      proof: "Every data share and AI prompt passes Microsoft Purview sensitivity label & DLP gates first—with pre-inference PII redaction and 7-year immutable compliance lineage.",
      anchor: "#overview"
    },
    {
      id: "cfo",
      label: "💰 I'm a CFO / FinOps",
      query: "byoc",
      headline: "CFO Lens: Client-Funded BYOC Compute ($0 CDS Markup) & 3.6x-4.8x ROI",
      proof: "Zero infrastructure markup: workloads execute inside your own cloud subscription with hard spend & token caps and verified 2.8-month payback.",
      anchor: "#discover"
    },
    {
      id: "architect",
      label: "🏗️ I'm a VP Data / Architect",
      query: "fabric",
      headline: "Architect Lens: Vendor-Agnostic Infrastructure-as-Data (I-A-D)",
      proof: "Govern Microsoft Fabric, Databricks Unity Catalog, Snowflake, AWS, and On-Prem SQL from one declarative Dataverse metadata plane—no brittle tenant IaC sprawl.",
      anchor: "#discover"
    },
    {
      id: "ceo",
      label: "🚀 I'm a CEO / Executive",
      query: "14-day",
      headline: "Executive Lens: 14-Day Zero-Copy Proof of Value",
      proof: "Deploy certified, audit-ready data & AI products in under 3 weeks with full commercial traceability from intent to ROI.",
      anchor: "#discover"
    }
  ];

  let STOREFRONT_TAGS = [];
  let ACTIVE_LENS = null;
  let SHOW_SF_TAGS = true;

  function logExploreSignal(detail, cta) {
    try {
      const params = new URLSearchParams(window.location.search);
      fetch("/v1/discover/intent-signals", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          cta_source: cta || "Storefront Self-Guided Explorer",
          referral_detail: detail,
          utm_source: params.get("utm_source") || "direct",
          utm_medium: params.get("utm_medium") || "organic",
          utm_campaign: params.get("utm_campaign") || "self_guided_explore"
        })
      }).catch(() => {});
    } catch (e) {}
  }

  function renderExploreBar() {
    const host = document.getElementById("cds-self-guided-explorer");
    if (!host) return;
    const q = (document.getElementById("cdsSfTagSearch")?.value || "").trim().toLowerCase();
    const matches = STOREFRONT_TAGS.filter(t => {
      if (!q) return true;
      const hay = [t.tag, t.persona || "", t.description || "", ...(t.keywords || [])].join(" ").toLowerCase();
      return hay.includes(q);
    });

    const lensHtml = ACTIVE_LENS
      ? `<div style="margin-top:12px;padding:12px 16px;border-radius:12px;background:rgba(14,165,233,0.12);border:1px solid rgba(56,189,248,0.35);display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:10px;">
           <div>
             <div style="font-size:12px;font-weight:700;color:#7dd3fc;">${ACTIVE_LENS.headline}</div>
             <div style="font-size:12px;color:#e2e8f0;margin-top:3px;">${ACTIVE_LENS.proof}</div>
           </div>
           <a href="${ACTIVE_LENS.anchor}" style="padding:7px 14px;border-radius:8px;background:#38bdf8;color:#020617;font-weight:700;font-size:12px;text-decoration:none;white-space:nowrap;">Inspect Live Section →</a>
         </div>`
      : "";

    const pillsHtml = matches.map(t => `
      <button type="button" data-anchor="${t.anchor || '#discover'}" data-tag="${t.tag}"
        class="cds-sf-tag-pill"
        title="${t.description || ''}"
        style="padding:5px 11px;border-radius:999px;background:rgba(16,185,129,0.12);border:1px solid rgba(52,211,153,0.35);color:#a7f3d0;font-size:11px;font-weight:600;cursor:pointer;">
        # ${t.tag}
      </button>
    `).join("");

    host.innerHTML = `
      <div style="max-width:1200px;margin:16px auto;padding:18px 22px;border-radius:16px;background:linear-gradient(135deg,#0f172a 0%,#090d16 100%);border:1px solid rgba(56,189,248,0.28);color:#f8fafc;font-family:system-ui,-apple-system,sans-serif;box-shadow:0 12px 30px rgba(0,0,0,0.35);">
        <div style="display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:12px;">
          <div>
            <span style="font-size:11px;text-transform:uppercase;letter-spacing:0.08em;color:#38bdf8;font-weight:700;">GovernanceFirst™ Self-Guided Evaluation • Zero Sales Pressure</span>
            <h3 style="margin:3px 0 0;font-size:16px;font-weight:700;color:#ffffff;">Analyze GovernanceFirst™ at Your Own Leisure — Pick Your Role or Search Capabilities</h3>
          </div>
          <input id="cdsSfTagSearch" type="text" value="${q}" placeholder="Filter tags (Purview, Zero-PII, BYOC, Fabric, Databricks, On-Prem)..."
            style="min-width:270px;flex:1;max-width:380px;padding:8px 12px;border-radius:10px;background:#020617;border:1px solid #334155;color:#f8fafc;font-size:12px;" />
        </div>

        <div style="display:flex;flex-wrap:wrap;gap:8px;margin-top:12px;">
          ${PERSONA_LENSES.map(l => `
            <button type="button" data-lens="${l.id}" class="cds-sf-lens-btn"
              style="padding:7px 13px;border-radius:10px;font-size:12px;font-weight:700;cursor:pointer;border:1px solid ${ACTIVE_LENS && ACTIVE_LENS.id === l.id ? '#38bdf8' : '#334155'};background:${ACTIVE_LENS && ACTIVE_LENS.id === l.id ? '#38bdf8' : '#020617'};color:${ACTIVE_LENS && ACTIVE_LENS.id === l.id ? '#020617' : '#e2e8f0'};">
              ${l.label}
            </button>
          `).join("")}
        </div>

        ${lensHtml}

        <div style="display:flex;flex-wrap:wrap;gap:6px;margin-top:12px;align-items:center;justify-content:space-between;">
          <div style="display:flex;flex-wrap:wrap;gap:6px;align-items:center;">
            ${SHOW_SF_TAGS ? `<span style="font-size:11px;color:#94a3b8;margin-right:4px;">Capability Tags:</span>${pillsHtml || '<span style="font-size:11px;color:#64748b;">No matching tags</span>'}` : '<span style="font-size:11px;color:#64748b;">Capability tags hidden</span>'}
          </div>
          <button type="button" id="cdsToggleSfTagsLocal" style="padding:4px 10px;border-radius:8px;background:#020617;border:1px solid #334155;color:#94a3b8;font-size:11px;cursor:pointer;">
            ${SHOW_SF_TAGS ? 'Hide Tags' : 'Show Tags'}
          </button>
        </div>
      </div>
    `;

    document.getElementById("cdsSfTagSearch")?.addEventListener("input", renderExploreBar);
    document.getElementById("cdsToggleSfTagsLocal")?.addEventListener("click", () => {
      SHOW_SF_TAGS = !SHOW_SF_TAGS;
      renderExploreBar();
    });
    host.querySelectorAll(".cds-sf-lens-btn").forEach(btn => {
      btn.addEventListener("click", () => {
        const id = btn.getAttribute("data-lens");
        ACTIVE_LENS = PERSONA_LENSES.find(x => x.id === id) || null;
        if (ACTIVE_LENS) {
          logExploreSignal(`Selected Persona Lens: ${ACTIVE_LENS.label}`, "Storefront Persona Lens");
        }
        renderExploreBar();
      });
    });
    host.querySelectorAll(".cds-sf-tag-pill").forEach(pill => {
      pill.addEventListener("click", () => {
        const tag = pill.getAttribute("data-tag");
        const anchor = pill.getAttribute("data-anchor") || "#discover";
        logExploreSignal(`Clicked Capability Tag: ${tag}`, "Storefront Capability Tag");
        if (anchor.startsWith("#")) {
          const el = document.querySelector(anchor);
          if (el) el.scrollIntoView({ behavior: "smooth" });
        }
      });
    });
  }

  async function init() {
    const container = document.createElement("div");
    container.id = "cds-self-guided-explorer";
    const mainEl = document.querySelector("main") || document.body;
    mainEl.insertBefore(container, mainEl.firstChild);

    try {
      const [res, visRes] = await Promise.all([
        fetch("/v1/marketing/search-tags"),
        fetch("/v1/marketing/tags-visibility")
      ]);
      if (res.ok) {
        const data = await res.json();
        STOREFRONT_TAGS = (data.tags || []).filter(t => t.surface === "Storefront (/ui)");
      }
      if (visRes.ok) {
        const vis = await visRes.json();
        SHOW_SF_TAGS = vis.show_storefront_tags !== false;
      }
    } catch (e) {}
    renderExploreBar();
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init);
  } else {
    init();
  }
})();
