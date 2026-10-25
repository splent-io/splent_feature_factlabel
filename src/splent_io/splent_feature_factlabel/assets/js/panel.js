// The FM Fact Label panel of the file workbench (hooks/factlabel_panel.html):
// it draws the label of the open model when the workbench sends its content
// (hubfile's workbench:loading, workbench:content and workbench:panel-toggled
// events) and downloads it as an SVG. It was the inline script of
// hooks/factlabel_scripts.html; the bundle is classic and loads where that
// script was, after hubfile's workbench script.
//
// d3 and the title's face, Libre Franklin Black (@fontsource/libre-franklin,
// OFL-1.1), are npm dependencies the bundle ships: the face is declared in
// dist/factlabel.css, which the template links, and nothing comes from a CDN.
import * as d3 from "d3";
import "@fontsource/libre-franklin/900.css";
import TITLE_FONT from "@fontsource/libre-franklin/files/libre-franklin-latin-900-normal.woff2";

import { drawFMFactLabel } from "./scripts.js";

const currentFileId = () => (window.workbenchCurrentFileId ? window.workbenchCurrentFileId() : null);
const findModel = id => ((window.WORKBENCH && window.WORKBENCH.models) || []).find(m => m.id === id);

function setFactLabelLoading(loading) {
    const sk = document.getElementById('factLabelSkeleton');
    if (sk) sk.classList.toggle('d-none', !loading);
    const chart = document.getElementById('FMFactLabelChart');
    if (chart) chart.style.visibility = loading ? 'hidden' : 'visible';
}

// ---------- FactLabel ----------
function renderFactLabelForCurrentFile() {
    if (!currentFileId()) return;
    setFactLabelLoading(true);
    fetch(`/factlabel/view/${currentFileId()}`)
        .then(r => r.json())
        .then(data => renderFactLabelContent(data.success ? data.content : null, !!data.success))
        .catch(() => renderFactLabelContent(null, false));
}

function renderFactLabelContent(content, ready) {
    const svgEl = document.getElementById('FMFactLabelChart');
    if (!svgEl) return;
    setFactLabelLoading(false);
    d3.select(svgEl).selectAll('*').remove();
    // Reset any responsiveness styling from a previous render
    svgEl.removeAttribute('viewBox');
    svgEl.removeAttribute('width');
    svgEl.removeAttribute('height');
    svgEl.style.maxWidth = '';

    if (ready && content) {
        loadTitleFace();
        drawFMFactLabel(content);
        makeFactLabelResponsive(svgEl);
    } else {
        svgEl.setAttribute('viewBox', '0 0 400 60');
        svgEl.style.maxWidth = '400px';
        d3.select(svgEl)
          .append('text')
          .attr('x', '50%').attr('y', '50%')
          .attr('text-anchor', 'middle').attr('dominant-baseline', 'middle')
          .attr('font-size', '14px').attr('fill', '#999')
          .text(ready ? 'Empty FactLabel' : 'FactLabel not yet available');
    }
}

// drawFMFactLabel hard-codes pixel width/height on the SVG, which leaves huge
// empty space in wide columns and/or forces an inner scroll. Convert those
// dimensions into a viewBox so the SVG scales with CSS, cap max-width at the
// natural width, and re-measure the content's bounding box on every
// collapse/expand so the container tracks the actual rendered height instead
// of reserving the fully-expanded height up front.
function makeFactLabelResponsive(svgEl) {
    const w = parseFloat(svgEl.getAttribute('width'));
    if (!w) return;
    svgEl.removeAttribute('width');
    svgEl.removeAttribute('height');
    svgEl.style.maxWidth = `${w}px`;

    let rafId = 0;
    const refit = () => {
        if (rafId) cancelAnimationFrame(rafId);
        rafId = requestAnimationFrame(() => {
            rafId = 0;
            let bbox;
            try { bbox = svgEl.getBBox(); } catch (_) { return; }
            if (!bbox || !bbox.height) return;
            const PAD = 4;
            svgEl.setAttribute('viewBox', `0 0 ${w} ${bbox.y + bbox.height + PAD}`);
        });
    };

    if (svgEl._factlabelObserver) svgEl._factlabelObserver.disconnect();
    // Only watch structural changes — d3's collapse/expand uses enter/exit
    // joins, so childList + subtree catches them. Watching attributes would
    // re-enter this callback when we set viewBox ourselves.
    const obs = new MutationObserver(refit);
    obs.observe(svgEl, { childList: true, subtree: true });
    svgEl._factlabelObserver = obs;
    refit();
}

// The title's face as an @font-face with the font inside, for the SVG a
// visitor downloads: the page's stylesheet does not travel with the file,
// and the file names no other origin. Read once the label is first drawn,
// so the download that follows stays one click.
let titleFace = null;
function loadTitleFace() {
    if (titleFace !== null) return;
    titleFace = '';
    fetch(TITLE_FONT)
        .then(r => (r.ok ? r.blob() : Promise.reject(r.status)))
        .then(blob => new Promise((resolve, reject) => {
            const reader = new FileReader();
            reader.onload = () => resolve(reader.result);
            reader.onerror = reject;
            reader.readAsDataURL(blob);
        }))
        .then(url => {
            titleFace = `@font-face{font-family:'Libre Franklin';font-style:normal;font-weight:900;src:url(${url}) format('woff2')}`;
        })
        .catch(() => {});
}

// Serialize the rendered FactLabel SVG and trigger a download. Named after the
// current model so users can distinguish files when downloading multiple.
function downloadFactLabelSvg() {
    const svgEl = document.getElementById('FMFactLabelChart');
    if (!svgEl || !svgEl.hasChildNodes()) return;
    const clone = svgEl.cloneNode(true);
    if (!clone.getAttribute('xmlns')) clone.setAttribute('xmlns', 'http://www.w3.org/2000/svg');
    if (!clone.getAttribute('xmlns:xlink')) clone.setAttribute('xmlns:xlink', 'http://www.w3.org/1999/xlink');
    if (titleFace) {
        const style = document.createElementNS('http://www.w3.org/2000/svg', 'style');
        style.textContent = titleFace;
        clone.insertBefore(style, clone.firstChild);
    }
    const svgString = new XMLSerializer().serializeToString(clone);
    const blob = new Blob(['<?xml version="1.0" encoding="UTF-8"?>\n', svgString], { type: 'image/svg+xml;charset=utf-8' });
    const url = URL.createObjectURL(blob);
    const model = findModel(currentFileId());
    const base = model ? model.name.replace(/\.[^.]+$/, '') : 'factlabel';
    const a = document.createElement('a');
    a.href = url;
    a.download = `${base}-factlabel.svg`;
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    URL.revokeObjectURL(url);
}

document.addEventListener('DOMContentLoaded', () => {
    const dlBtn = document.getElementById('workbench-factlabel-download');
    if (dlBtn) dlBtn.addEventListener('click', downloadFactLabelSvg);
});
document.addEventListener('workbench:loading', () => setFactLabelLoading(true));
document.addEventListener('workbench:content', (e) => {
    const data = e.detail.data;
    if (!data) { setFactLabelLoading(false); return; }
    renderFactLabelContent(data.factlabel, data.factlabel_ready);
});
document.addEventListener('workbench:panel-toggled', (e) => {
    if (e.detail.key === 'factlabel' && !e.detail.collapsed) setTimeout(renderFactLabelForCurrentFile, 0);
});
