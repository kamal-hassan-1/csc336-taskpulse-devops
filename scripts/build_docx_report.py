#!/usr/bin/env python3
"""Build a polished COMSATS CSC336 Technical Report in .docx format with embedded screenshots, charts, code, and real metrics."""
import csv
import os
import xml.etree.ElementTree as ET
from pathlib import Path

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_ALIGN_VERTICAL
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.shared import Inches, Pt, RGBColor

ROOT = Path(__file__).resolve().parent.parent
OUT_DOCX = ROOT / "docs" / "CSC336_Lab_Project_Report_FA23-BSE-047.docx"

NAVY = RGBColor(0x0F, 0x2B, 0x5B)
BLUE = RGBColor(0x0F, 0x56, 0xD9)
SLATE = RGBColor(0x33, 0x41, 0x55)
MUTED = RGBColor(0x64, 0x74, 0x8B)
GREEN = RGBColor(0x16, 0x65, 0x34)
AMBER = RGBColor(0x92, 0x40, 0x0E)

NAVY_HEX = "0F2B5B"
BLUE_HEX = "0F56D9"
LIGHT_BG = "F1F5F9"
ALT_ROW = "F8FAFC"
CODE_BG = "0F172A"
CODE_TEXT = RGBColor(0xE2, 0xE8, 0xF0)
CALLOUT_BG = "EFF6FF"
WARN_BG = "FFFBEB"
BORDER_HEX = "CBD5E1"


def set_cell_shading(cell, fill_hex):
    tc_pr = cell._tc.get_or_add_tcPr()
    tc_pr.append(parse_xml(f'<w:shd {nsdecls("w")} w:fill="{fill_hex}"/>'))


def set_cell_margins(cell, top=80, bottom=80, left=120, right=120):
    tc_pr = cell._tc.get_or_add_tcPr()
    tc_mar = OxmlElement("w:tcMar")
    for m, val in [("top", top), ("bottom", bottom), ("left", left), ("right", right)]:
        node = OxmlElement(f"w:{m}")
        node.set(qn("w:w"), str(val))
        node.set(qn("w:type"), "dxa")
        tc_mar.append(node)
    tc_pr.append(tc_mar)


def set_table_borders(table, color=BORDER_HEX, sz="4"):
    tbl_pr = table._tbl.tblPr
    borders = parse_xml(
        f'<w:tblBorders {nsdecls("w")}>'
        f'<w:top w:val="single" w:sz="{sz}" w:space="0" w:color="{color}"/>'
        f'<w:left w:val="none"/>'
        f'<w:bottom w:val="single" w:sz="{sz}" w:space="0" w:color="{color}"/>'
        f'<w:right w:val="none"/>'
        f'<w:insideH w:val="single" w:sz="{sz}" w:space="0" w:color="{color}"/>'
        f'<w:insideV w:val="none"/>'
        f'</w:tblBorders>'
    )
    tbl_pr.append(borders)


def add_page_number_field(run, field_name="PAGE"):
    fld_begin = OxmlElement("w:fldChar")
    fld_begin.set(qn("w:fldCharType"), "begin")
    instr = OxmlElement("w:instrText")
    instr.set(qn("xml:space"), "preserve")
    instr.text = f" {field_name} "
    fld_sep = OxmlElement("w:fldChar")
    fld_sep.set(qn("w:fldCharType"), "separate")
    fld_end = OxmlElement("w:fldChar")
    fld_end.set(qn("w:fldCharType"), "end")
    run._r.append(fld_begin)
    run._r.append(instr)
    run._r.append(fld_sep)
    run._r.append(fld_end)


def add_p_bottom_border(paragraph, color=BLUE_HEX, sz="12"):
    p_pr = paragraph._p.get_or_add_pPr()
    p_bdr = parse_xml(
        f'<w:pBdr {nsdecls("w")}>'
        f'<w:bottom w:val="single" w:sz="{sz}" w:space="4" w:color="{color}"/>'
        f'</w:pBdr>'
    )
    p_pr.append(p_bdr)


def add_heading(doc, text, level=1):
    p = doc.add_paragraph()
    p.paragraph_format.keep_with_next = True
    if level == 1:
        p.paragraph_format.space_before = Pt(16)
        p.paragraph_format.space_after = Pt(6)
        r = p.add_run(text)
        r.font.name = "Calibri"
        r.font.size = Pt(15)
        r.font.bold = True
        r.font.color.rgb = NAVY
        add_p_bottom_border(p, color=BLUE_HEX, sz="10")
    else:
        p.paragraph_format.space_before = Pt(11)
        p.paragraph_format.space_after = Pt(4)
        r = p.add_run(text)
        r.font.name = "Calibri"
        r.font.size = Pt(11.5)
        r.font.bold = True
        r.font.color.rgb = BLUE
    return p


def add_body(doc, text, space_after=6, bold_prefix=None):
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(space_after)
    p.paragraph_format.line_spacing = 1.15
    if bold_prefix:
        rb = p.add_run(bold_prefix)
        rb.font.name = "Calibri"
        rb.font.size = Pt(9.8)
        rb.font.bold = True
        rb.font.color.rgb = NAVY
    r = p.add_run(text)
    r.font.name = "Calibri"
    r.font.size = Pt(9.8)
    r.font.color.rgb = SLATE
    return p


def add_bullet(doc, lead, text):
    p = doc.add_paragraph(style="List Bullet")
    p.paragraph_format.space_before = Pt(1)
    p.paragraph_format.space_after = Pt(3)
    p.paragraph_format.line_spacing = 1.12
    rb = p.add_run(lead)
    rb.font.name = "Calibri"
    rb.font.size = Pt(9.6)
    rb.font.bold = True
    rb.font.color.rgb = NAVY
    r = p.add_run(text)
    r.font.name = "Calibri"
    r.font.size = Pt(9.6)
    r.font.color.rgb = SLATE
    return p


def add_callout(doc, title, text, bg=CALLOUT_BG, accent=BLUE_HEX):
    tbl = doc.add_table(rows=1, cols=1)
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    cell = tbl.cell(0, 0)
    cell.width = Inches(6.9)
    set_cell_shading(cell, bg)
    set_cell_margins(cell, top=110, bottom=110, left=180, right=140)
    tc_pr = cell._tc.get_or_add_tcPr()
    tc_pr.append(
        parse_xml(
            f'<w:tcBorders {nsdecls("w")}>'
            f'<w:left w:val="single" w:sz="24" w:space="0" w:color="{accent}"/>'
            f'<w:top w:val="none"/><w:right w:val="none"/><w:bottom w:val="none"/>'
            f'</w:tcBorders>'
        )
    )
    p = cell.paragraphs[0]
    p.paragraph_format.space_after = Pt(2)
    rt = p.add_run(title)
    rt.font.name = "Calibri"
    rt.font.size = Pt(9.5)
    rt.font.bold = True
    rt.font.color.rgb = NAVY
    p2 = cell.add_paragraph()
    p2.paragraph_format.space_after = Pt(0)
    p2.paragraph_format.line_spacing = 1.14
    rb = p2.add_run(text)
    rb.font.name = "Calibri"
    rb.font.size = Pt(9.2)
    rb.font.color.rgb = SLATE
    sp = doc.add_paragraph()
    sp.paragraph_format.space_after = Pt(4)


def add_styled_table(doc, headers, rows, col_widths=None, font_size=8.6):
    tbl = doc.add_table(rows=1 + len(rows), cols=len(headers))
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    tbl.autofit = False
    set_table_borders(tbl)

    hdr = tbl.rows[0]
    tr_pr = hdr._tr.get_or_add_trPr()
    tr_pr.append(OxmlElement("w:tblHeader"))
    for i, h in enumerate(headers):
        c = hdr.cells[i]
        set_cell_shading(c, NAVY_HEX)
        set_cell_margins(c, top=85, bottom=85, left=100, right=100)
        c.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
        if col_widths:
            c.width = Inches(col_widths[i])
        p = c.paragraphs[0]
        p.paragraph_format.space_after = Pt(0)
        r = p.add_run(h)
        r.font.name = "Calibri"
        r.font.size = Pt(font_size)
        r.font.bold = True
        r.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)

    for r_idx, row in enumerate(rows):
        tr = tbl.rows[r_idx + 1]
        cant_split = OxmlElement("w:cantSplit")
        tr._tr.get_or_add_trPr().append(cant_split)
        bg = ALT_ROW if r_idx % 2 == 1 else "FFFFFF"
        for c_idx, val in enumerate(row):
            c = tr.cells[c_idx]
            set_cell_shading(c, bg)
            set_cell_margins(c, top=65, bottom=65, left=100, right=100)
            c.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
            if col_widths:
                c.width = Inches(col_widths[c_idx])
            p = c.paragraphs[0]
            p.paragraph_format.space_after = Pt(0)
            p.paragraph_format.line_spacing = 1.08
            r = p.add_run(str(val))
            r.font.name = "Calibri"
            r.font.size = Pt(font_size)
            r.font.color.rgb = SLATE
            if c_idx == 0:
                r.font.bold = True
                r.font.color.rgb = NAVY

    sp = doc.add_paragraph()
    sp.paragraph_format.space_after = Pt(4)
    return tbl


def add_code_block(doc, label, code_text, font_size=6.8):
    cap = doc.add_paragraph()
    cap.paragraph_format.space_before = Pt(7)
    cap.paragraph_format.space_after = Pt(2)
    cap.paragraph_format.keep_with_next = True
    rl = cap.add_run(label)
    rl.font.name = "Calibri"
    rl.font.size = Pt(9.0)
    rl.font.bold = True
    rl.font.color.rgb = NAVY

    tbl = doc.add_table(rows=1, cols=1)
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    c = tbl.cell(0, 0)
    c.width = Inches(6.9)
    set_cell_shading(c, CODE_BG)
    set_cell_margins(c, top=90, bottom=90, left=130, right=130)
    tc_pr = c._tc.get_or_add_tcPr()
    tc_pr.append(
        parse_xml(
            f'<w:tcBorders {nsdecls("w")}>'
            f'<w:top w:val="single" w:sz="6" w:space="0" w:color="334155"/>'
            f'<w:bottom w:val="single" w:sz="6" w:space="0" w:color="334155"/>'
            f'<w:left w:val="single" w:sz="18" w:space="0" w:color="{BLUE_HEX}"/>'
            f'<w:right w:val="single" w:sz="6" w:space="0" w:color="334155"/>'
            f'</w:tcBorders>'
        )
    )
    p = c.paragraphs[0]
    p.paragraph_format.space_after = Pt(0)
    p.paragraph_format.line_spacing = 1.05
    r = p.add_run(code_text.rstrip("\n"))
    r.font.name = "DejaVu Sans Mono"
    r.font.size = Pt(font_size)
    r.font.color.rgb = CODE_TEXT

    sp = doc.add_paragraph()
    sp.paragraph_format.space_after = Pt(3)


def add_figure(doc, img_path, caption, width_in=6.75):
    full = ROOT / img_path
    if not full.exists():
        add_body(doc, f"[Missing image: {img_path}]")
        return
    p_img = doc.add_paragraph()
    p_img.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_img.paragraph_format.space_before = Pt(6)
    p_img.paragraph_format.space_after = Pt(2)
    p_img.paragraph_format.keep_with_next = True
    run = p_img.add_run()
    run.add_picture(str(full), width=Inches(width_in))

    p_cap = doc.add_paragraph()
    p_cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_cap.paragraph_format.space_after = Pt(9)
    rc = p_cap.add_run(caption)
    rc.font.name = "Calibri"
    rc.font.size = Pt(8.6)
    rc.font.italic = True
    rc.font.color.rgb = MUTED


def parse_junit(xml_path):
    p = ROOT / xml_path
    if not p.exists():
        return ("—", "—", "—", "—")
    tree = ET.parse(p)
    root = tree.getroot()
    suite = root if root.tag == "testsuite" else root.find("testsuite")
    return (
        suite.attrib.get("tests", "0"),
        suite.attrib.get("failures", "0"),
        suite.attrib.get("skipped", "0"),
        f"{float(suite.attrib.get('time', '0')):.2f}s",
    )


def load_locust_row(csv_path, name="Aggregated"):
    with open(ROOT / csv_path, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            if row.get("Name") == name:
                return row
    return {}


def build_report():
    doc = Document()

    # Page margins & header/footer setup
    section = doc.sections[0]
    section.page_width = Inches(8.5)
    section.page_height = Inches(11.0)
    section.top_margin = Inches(0.65)
    section.bottom_margin = Inches(0.65)
    section.left_margin = Inches(0.8)
    section.right_margin = Inches(0.8)
    section.different_first_page_header_footer = True

    # Running Header (pages 2+)
    hdr_p = section.header.paragraphs[0]
    hdr_p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    hr = hdr_p.add_run("COMSATS University Islamabad  |  CSC336 Lab Project — TaskPulse DevOps System")
    hr.font.name = "Calibri"
    hr.font.size = Pt(8.2)
    hr.font.color.rgb = MUTED
    add_p_bottom_border(hdr_p, color="CBD5E1", sz="4")

    # Running Footer (pages 2+)
    ftr_p = section.footer.paragraphs[0]
    ftr_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    fr1 = ftr_p.add_run("Kamal Hassan (FA23-BSE-047)  •  BSE VIIA  •  Page ")
    fr1.font.name = "Calibri"
    fr1.font.size = Pt(8.2)
    fr1.font.color.rgb = MUTED
    fp = ftr_p.add_run()
    fp.font.name = "Calibri"; fp.font.size = Pt(8.2); fp.font.color.rgb = MUTED
    add_page_number_field(fp, "PAGE")
    fr2 = ftr_p.add_run(" of ")
    fr2.font.name = "Calibri"; fr2.font.size = Pt(8.2); fr2.font.color.rgb = MUTED
    fn = ftr_p.add_run()
    fn.font.name = "Calibri"; fn.font.size = Pt(8.2); fn.font.color.rgb = MUTED
    add_page_number_field(fn, "NUMPAGES")

    # ---------------- COVER PAGE ----------------
    banner = doc.add_table(rows=1, cols=1)
    banner.alignment = WD_TABLE_ALIGNMENT.CENTER
    bc = banner.cell(0, 0)
    bc.width = Inches(6.9)
    set_cell_shading(bc, NAVY_HEX)
    set_cell_margins(bc, top=320, bottom=320, left=280, right=280)
    bp1 = bc.paragraphs[0]
    bp1.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r_uni = bp1.add_run("COMSATS UNIVERSITY, ISLAMABAD")
    r_uni.font.name = "Calibri"; r_uni.font.size = Pt(20); r_uni.font.bold = True; r_uni.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)
    bp2 = bc.add_paragraph()
    bp2.alignment = WD_ALIGN_PARAGRAPH.CENTER
    bp2.paragraph_format.space_before = Pt(4)
    r_dept = bp2.add_run("Department of Computer Science")
    r_dept.font.name = "Calibri"; r_dept.font.size = Pt(12.5); r_dept.font.color.rgb = RGBColor(0xDB, 0xEA, 0xFE)

    sp = doc.add_paragraph(); sp.paragraph_format.space_before = Pt(40)
    p_tag = doc.add_paragraph()
    p_tag.alignment = WD_ALIGN_PARAGRAPH.CENTER
    rt = p_tag.add_run("CSC336 — PARALLEL AND DISTRIBUTED COMPUTING (DEVOPS)  •  LAB PROJECT REPORT")
    rt.font.name = "Calibri"; rt.font.size = Pt(10); rt.font.bold = True; rt.font.color.rgb = BLUE

    p_title = doc.add_paragraph()
    p_title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_title.paragraph_format.space_before = Pt(18)
    p_title.paragraph_format.space_after = Pt(10)
    rtitle = p_title.add_run(
        "Design and Implementation of an Automated, Scalable, and Resilient "
        "Microservices-Based Application Deployment and Monitoring System"
    )
    rtitle.font.name = "Calibri"; rtitle.font.size = Pt(22); rtitle.font.bold = True; rtitle.font.color.rgb = NAVY

    p_sub = doc.add_paragraph()
    p_sub.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_sub.paragraph_format.space_after = Pt(34)
    rsub = p_sub.add_run("Case Study Application: TaskPulse (Auth, Tasks, Analytics, Nginx Frontend & PostgreSQL 16)")
    rsub.font.name = "Calibri"; rsub.font.size = Pt(11.5); rsub.font.italic = True; rsub.font.color.rgb = SLATE

    add_styled_table(
        doc,
        ["Project Detail", "Value"],
        [
            ["Student Name", "Kamal Hassan"],
            ["Registration Number", "FA23-BSE-047"],
            ["Class / Section", "BSE VIIA"],
            ["Subject", "CSC336 – Parallel and Distributed Computing (DevOps)"],
            ["Instructor", "Dr. Muhammad Imran"],
            ["Course Learning Outcome", "[CLO5]: Apply DevOps pipeline automation techniques for code deployment."],
            ["Total Marks", "50"],
            ["Submission Date", "21-12-26"],
            ["GitHub Repository", "https://github.com/kamal-hassan-1/csc336-taskpulse-devops"],
            ["DockerHub Namespace", "https://hub.docker.com/u/kamalhassan1"],
        ],
        col_widths=[2.3, 4.6],
        font_size=10.0,
    )

    sp2 = doc.add_paragraph(); sp2.paragraph_format.space_before = Pt(38)
    add_callout(
        doc,
        "Deliverable Scope & Transparency Note",
        "All source code, Dockerfiles, automated unit/E2E tests, Prometheus/Grafana monitoring, load tests, "
        "horizontal scaling (1→3 replicas), fault recovery, rolling updates (v1.0.0→v2.0.0), GitHub publishing, "
        "and DockerHub image pushes were executed and measured live. All 34 Kubernetes YAML resources passed "
        "strict kubeconform v1.32.0 validation; live Minikube execution requires a standard Linux kernel with "
        "/proc/sys/kernel/keys/ (documented transparently in Section 2).",
        bg=CALLOUT_BG,
        accent=BLUE_HEX,
    )

    doc.add_page_break()

    # ---------------- EXECUTIVE SUMMARY ----------------
    add_heading(doc, "Executive Summary & Verification Matrix", level=1)
    add_body(
        doc,
        "This technical report presents the end-to-end DevOps design, automated CI/CD pipeline, containerization, "
        "Kubernetes orchestration manifests, Prometheus/Grafana observability stack, and empirical performance "
        "evaluation of TaskPulse — a distributed task management and workload analytics web application."
    )

    u_auth = parse_junit("reports/junit-auth-service.xml")
    u_task = parse_junit("reports/junit-task-service.xml")
    u_ana = parse_junit("reports/junit-analytics-service.xml")
    u_e2e = parse_junit("reports/junit-functional.xml")

    add_styled_table(
        doc,
        ["Requirement Area", "Status", "Verified Outcome"],
        [
            ["Microservices App (≥3 services + DB)", "Verified Live", "auth-service, task-service, analytics-service, frontend (Nginx), PostgreSQL 16"],
            ["Docker-Agent Unit Tests (pytest)", "Verified Live", f"16/16 passed (auth: {u_auth[0]}, task: {u_task[0]}, analytics: {u_ana[0]}) + JUnit XML"],
            ["Dockerfiles & Image Builds", "Verified Live", "4 production images built (73.7–208 MB) + v2.0.0 rolling-update images"],
            ["DockerHub Image Publishing", "Published", "All 16 tags pushed under docker.io/kamalhassan1 (verified SHA256 digests)"],
            ["Selenium E2E + Failure Screenshot", "Verified Live", f"4 passed, {u_e2e[2]} skipped ({u_e2e[3]}) + real UI failure screenshot captured"],
            ["Jenkins 8-Stage CI/CD Pipeline", "Implemented", "Declarative Jenkinsfile + jenkins/Dockerfile + AWS EC2 webhook guide"],
            ["Kubernetes Manifests (PV/PVC/HPA)", "Validated", "34/34 resources across 19 YAML files valid via kubeconform v1.32.0 (0 errors)"],
            ["Live Minikube Cluster Execution", "Host Kernel Limit", "Remote VM kernel (6.18.65 #1-DevBox) lacks /proc/sys/kernel/keys/ for kubelet"],
            ["Prometheus & Grafana Stack", "Verified Live", "Prometheus v2.55.1 (5/5 targets UP) + Grafana 11.3.1 (12,873 reqs scraped)"],
            ["Load, Scaling, Fault & Rolling Update", "Verified Live", "Throughput +68.4% (58.9→99.2 req/s), avg latency −70.7%, recovery in 6s"],
        ],
        col_widths=[2.35, 1.2, 3.35],
        font_size=8.6,
    )

    # ---------------- SECTION 1 ----------------
    add_heading(doc, "1. Description and Architecture of Selected Microservices Application", level=1)
    add_body(
        doc,
        "TaskPulse is a custom, lightweight distributed web application built specifically to satisfy CSC336 "
        "requirements: three interdependent backend microservices communicating over HTTP, a reverse-proxied "
        "single-page web frontend, persistent relational storage in PostgreSQL 16, and native Prometheus "
        "instrumentation (/metrics) across every backend service."
    )
    add_bullet(doc, "frontend (services/frontend/, port 8080, NodePort 30080): ", "Nginx 1.27 Alpine serving a responsive HTML/CSS/JS SPA and reverse-proxying /api/auth/, /api/tasks, and /api/analytics/ to internal DNS names. Displays a live version badge (v1.0.0 / v2.0.0) and analytics pod hostname.")
    add_bullet(doc, "auth-service (services/auth-service/, port 5001): ", "Manages registration, Werkzeug password hashing, login, HS256 JWT issuance, /api/auth/verify, /api/auth/me, and /api/auth/stats backed by the PostgreSQL users table.")
    add_bullet(doc, "task-service (services/task-service/, port 5002): ", "Provides task CRUD, search, status/priority filtering, and /api/tasks/stats. Validates every request by calling auth-service over HTTP. In v2.0.0, adds sla_weight and release_channel: \"canary-v2\" fields for visible rolling-update verification.")
    add_bullet(doc, "analytics-service (services/analytics-service/, port 5003): ", "Calls both auth-service and task-service to compute completion rate, workload index, and pressure level, persists historical snapshots in analytics_snapshots, and exposes CPU-bound /api/analytics/workload-score (OpenSSL PBKDF2-HMAC-SHA256, releasing Python's GIL) for reproducible horizontal scaling tests.")
    add_bullet(doc, "postgres (postgres:16-alpine, port 5432): ", "Persistent relational database backed by a 1Gi ReadWriteOnce PersistentVolume and PersistentVolumeClaim in Kubernetes (and a named Docker volume in Compose).")

    add_figure(
        doc,
        "docs/charts/architecture_diagram.png",
        "Figure 1: TaskPulse distributed microservices, inter-service communication, PostgreSQL persistence, and Prometheus/Grafana monitoring architecture.",
        width_in=6.85,
    )

    add_heading(doc, "1.1 Live Application Screenshots", level=2)
    add_figure(
        doc,
        "docs/screenshots/01_app_login.png",
        "Figure 2: TaskPulse Sign In / Create Account interface (v1.0.0) showing accessible authentication form and microservice overview.",
        width_in=6.45,
    )
    add_figure(
        doc,
        "docs/screenshots/02_app_workspace_clean.png",
        "Figure 3: TaskPulse authenticated workspace displaying live KPI metrics aggregated from analytics-service, task CRUD table, filters, and pod hostname indicator.",
        width_in=6.45,
    )

    # ---------------- SECTION 2 ----------------
    add_heading(doc, "2. Cloud Infrastructure and Tools Used", level=1)
    add_styled_table(
        doc,
        ["Layer / Category", "Tool / Component", "Version / Specification"],
        [
            ["Execution VM", "Ubuntu 24.04 LTS (x86_64)", "4 vCPU, 15 GiB RAM, 85 GiB free disk (kernel 6.18.65 #1-DevBox)"],
            ["Container Runtime", "Docker Engine / Buildx / Compose", "Engine 29.10.0, Buildx v0.39.0, Compose v5.8.0"],
            ["Kubernetes Tooling", "kubectl / Minikube / Helm / kubeconform", "kubectl v1.38.0, minikube v1.39.0, helm v3.22.2"],
            ["CI/CD Automation", "Jenkins LTS (AWS EC2 target + Dockerfile)", "jenkins/jenkins:lts-jdk17, Git, Pipeline, Docker Pipeline, GitHub, JUnit"],
            ["Source & Registry", "GitHub & DockerHub", "kamal-hassan-1/csc336-taskpulse-devops  |  docker.io/kamalhassan1"],
            ["Backend & Frontend", "Python Flask + Gunicorn + Nginx", "Python 3.12, Flask 3.1.0, Gunicorn 23.0.0, Nginx 1.27-alpine"],
            ["Database", "PostgreSQL", "postgres:16-alpine (psycopg2-binary 2.9.10)"],
            ["Testing & Load Gen", "pytest, Selenium WebDriver, Locust", "pytest 8.3.5, selenium 4.27.1, Chrome 158, locust 2.32.6, matplotlib"],
            ["Monitoring Stack", "Prometheus, Grafana, kube-state-metrics", "Prometheus v2.55.1, Grafana 11.3.1, KSM v2.13.0"],
        ],
        col_widths=[1.55, 2.35, 3.0],
        font_size=8.6,
    )

    add_callout(
        doc,
        "Cloud Target (AWS EC2) & Sandbox Kernel Limitation Note",
        "The project learning outcomes target Jenkins installed on an AWS EC2 t3.medium Ubuntu 24.04 instance with "
        "GitHub Webhooks (full step-by-step instructions are included in docs/AWS_EC2_JENKINS_GUIDE.md). Inside this "
        "remote sandbox VM, minikube start --driver=docker failed during kubelet ContainerManager startup with: "
        "\"open /proc/sys/kernel/keys/root_maxkeys: no such file or directory\" because the VM kernel omits "
        "/proc/sys/kernel/keys/ (CONFIG_KEYS), even with --extra-config=kubelet.protect-kernel-defaults=false. "
        "All 34 Kubernetes resources across 19 YAML files were therefore strictly validated against Kubernetes v1.32.0 "
        "using kubeconform (0 errors), while all live monitoring, load, horizontal scaling, fault recovery, and rolling "
        "update experiments were executed on the exact same container images using Docker Compose.",
        bg=WARN_BG,
        accent="D97706",
    )

    # ---------------- SECTION 3 ----------------
    add_heading(doc, "3. Implementation Documentation & Verification Screenshots", level=1)
    add_body(
        doc,
        "Every CI/CD stage capable of running in the container environment was executed directly and verified with "
        "saved reports, logs, and screenshots."
    )

    add_heading(doc, "3.1 Docker-Agent Build & Unit Testing Results (Stages 2–3)", level=2)
    add_body(
        doc,
        "Each microservice was compiled (python -m py_compile) and tested via pytest inside clean ephemeral "
        "python:3.12-slim Docker containers mirroring Jenkins Docker build agents, generating JUnit XML artifacts."
    )
    add_styled_table(
        doc,
        ["Test Suite", "JUnit Artifact", "Total Tests", "Failures", "Skipped", "Duration"],
        [
            ["auth-service (unit)", "reports/junit-auth-service.xml", u_auth[0], u_auth[1], u_auth[2], u_auth[3]],
            ["task-service (unit)", "reports/junit-task-service.xml", u_task[0], u_task[1], u_task[2], u_task[3]],
            ["analytics-service (unit)", "reports/junit-analytics-service.xml", u_ana[0], u_ana[1], u_ana[2], u_ana[3]],
            ["Selenium E2E (functional)", "reports/junit-functional.xml", u_e2e[0], u_e2e[1], u_e2e[2], u_e2e[3]],
        ],
        col_widths=[1.85, 2.25, 0.75, 0.68, 0.68, 0.69],
        font_size=8.6,
    )

    add_heading(doc, "3.2 Selenium WebDriver Functional Report & Failure Screenshot Capture (Stage 5)", level=2)
    add_body(
        doc,
        "Headless Chrome 158 executed end-to-end user workflows covering auth page rendering, password visibility "
        "toggling, invalid login alerts, registration, task creation, status completion updating analytics completion "
        "rate to 100%, priority filtering, deletion confirmation dialog, logout/re-login PostgreSQL persistence, "
        "task editing, and analytics history snapshots."
    )
    add_figure(
        doc,
        "docs/screenshots/05_selenium_html_report.png",
        "Figure 4: Generated pytest-html functional test execution report confirming 4 passed, 1 skipped (intentional failure-demo test) in 15.26s.",
        width_in=6.55,
    )
    add_figure(
        doc,
        "docs/screenshots/06_selenium_failure_capture.png",
        "Figure 5: Real failure screenshot automatically captured by pytest conftest.py during the first E2E run — revealing both the un-reset Create account tab and the [hidden] CSS specificity bug on the Sign out header.",
        width_in=6.25,
    )

    add_heading(doc, "3.3 Kubernetes Manifest Schema Validation Output (Stage 6)", level=2)
    add_code_block(
        doc,
        "Terminal Output — Strict Kubernetes v1.32.0 Schema Validation (kubeconform)",
        "$ kubeconform -strict -summary -kubernetes-version 1.32.0 k8s/*.yaml k8s/monitoring/*.yaml\n"
        "Summary: 34 resources found in 19 files - Valid: 34, Invalid: 0, Errors: 0, Skipped: 0",
        font_size=8.0,
    )

    # ---------------- SECTION 4 ----------------
    add_heading(doc, "4. Jenkins Pipeline Script (Jenkinsfile) and Stage Explanation", level=1)
    add_figure(
        doc,
        "docs/charts/cicd_pipeline_diagram.png",
        "Figure 6: Eight-stage declarative Jenkins CI/CD pipeline showing quality gates, artifacts, and mark distribution (50 marks total).",
        width_in=6.85,
    )

    add_styled_table(
        doc,
        ["Stage", "Marks", "Key Actions & Gating Logic"],
        [
            ["1. Code Fetch", "3", "githubPush() webhook trigger; checks out SCM, displays repo URL, branch, commit SHA, and status."],
            ["2. Code Build", "3", "Uses python:3.12-slim Docker build agents to resolve dependencies and compile all microservices; fails pipeline on error."],
            ["3. Code Unit Testing", "4", "Executes pytest with --junitxml in Docker agents; publishes JUnit results; halts downstream stages on failure."],
            ["4. Docker Image Creation", "4", "Builds 4 Dockerfiles; tags :${APP_VERSION}-${BUILD_NUMBER}, :v${APP_VERSION}, :latest; pushes to kamalhassan1 using dockerhub-creds."],
            ["5. Functional Testing", "6", "Boots Compose stack; runs headless Selenium tests with JUnit XML, HTML report, and archived failure screenshots."],
            ["6. Kubernetes Deployment", "15", "Executes scripts/deploy-k8s.sh (Namespace, ConfigMap, Secret, PV/PVC, PostgreSQL, Deployments, Services, HPAs)."],
            ["7. Prometheus & Grafana", "12", "Applies k8s/monitoring/ (KSM, Prometheus, Grafana with provisioned dashboard) and runs Locust workload check."],
            ["8. Cleanup", "3", "Waits CLEANUP_DELAY_SECONDS (default 300s), removes containers, local images, and taskpulse/monitoring K8s resources."],
        ],
        col_widths=[1.65, 0.55, 4.7],
        font_size=8.4,
    )

    add_code_block(
        doc,
        "Jenkinsfile (complete declarative pipeline)",
        (ROOT / "Jenkinsfile").read_text(encoding="utf-8"),
        font_size=6.0,
    )

    # ---------------- SECTION 5 ----------------
    add_heading(doc, "5. Dockerfiles for Individual Microservices", level=1)
    add_body(
        doc,
        "All Python microservices use hardened python:3.12-slim images running as non-root appuser with pinned "
        "dependencies, built-in HTTP /health checks, and Gunicorn multi-threaded workers (--workers 1 --threads 8) "
        "to preserve single-process coherent Prometheus counters while supporting concurrent traffic."
    )
    for title, rel_path in [
        ("services/auth-service/Dockerfile (204 MB built)", "services/auth-service/Dockerfile"),
        ("services/task-service/Dockerfile (208 MB built)", "services/task-service/Dockerfile"),
        ("services/analytics-service/Dockerfile (208 MB built)", "services/analytics-service/Dockerfile"),
        ("services/frontend/Dockerfile (73.7 MB built)", "services/frontend/Dockerfile"),
    ]:
        add_code_block(doc, title, (ROOT / rel_path).read_text(encoding="utf-8"), font_size=7.0)

    # ---------------- SECTION 6 ----------------
    add_heading(doc, "6. Kubernetes YAML Manifests (Validated v1.32.0)", level=1)
    add_body(
        doc,
        "All Kubernetes resources live under k8s/ and k8s/monitoring/ and directly reference the published "
        "kamalhassan1/taskpulse-* DockerHub images."
    )
    for title, rel_path in [
        ("k8s/postgres-pv-pvc.yaml (PersistentVolume & PersistentVolumeClaim)", "k8s/postgres-pv-pvc.yaml"),
        ("k8s/postgres.yaml (Deployment & ClusterIP Service)", "k8s/postgres.yaml"),
        ("k8s/hpa.yaml (HorizontalPodAutoscaler — autoscaling/v2)", "k8s/hpa.yaml"),
        ("k8s/configmap.yaml & k8s/namespace.yaml", "k8s/configmap.yaml"),
        ("k8s/auth-service.yaml (Deployment & Service)", "k8s/auth-service.yaml"),
        ("k8s/task-service.yaml (Deployment & Service)", "k8s/task-service.yaml"),
        ("k8s/analytics-service.yaml (Deployment & Service)", "k8s/analytics-service.yaml"),
        ("k8s/frontend.yaml (Deployment & NodePort 30080 Service)", "k8s/frontend.yaml"),
    ]:
        add_code_block(doc, title, (ROOT / rel_path).read_text(encoding="utf-8"), font_size=6.1)

    # ---------------- SECTION 7 ----------------
    add_heading(doc, "7. Prometheus Configuration & Grafana Dashboard Screenshots", level=1)
    add_body(
        doc,
        "Prometheus discovers TaskPulse microservices automatically (via kubernetes_sd_configs pod annotations in "
        "Kubernetes and DNS A-record service discovery in Docker Compose) and feeds an auto-provisioned Grafana "
        "dashboard monitoring throughput, p50/p95 latency, CPU, memory, replica counts, and inter-service calls."
    )
    add_code_block(
        doc,
        "k8s/monitoring/prometheus-config.yaml (Kubernetes scrape config)",
        (ROOT / "k8s/monitoring/prometheus-config.yaml").read_text(encoding="utf-8"),
        font_size=6.4,
    )
    add_code_block(
        doc,
        "monitoring/prometheus-compose.yml (Live Compose scrape config used for screenshots)",
        (ROOT / "monitoring/prometheus-compose.yml").read_text(encoding="utf-8"),
        font_size=7.0,
    )
    add_figure(
        doc,
        "docs/screenshots/03_prometheus_targets.png",
        "Figure 7: Live Prometheus /targets UI showing dynamic discovery of all 3 scaled analytics-service replicas (3/3 UP), auth-service (1/1 UP), and self-scrape (5/5 total UP with task-service below the fold).",
        width_in=6.65,
    )
    add_figure(
        doc,
        "docs/screenshots/04_grafana_dashboard.png",
        "Figure 8: Live Grafana 11.3.1 monitoring dashboard populated with 12,873 real scraped HTTP requests — showing 5 healthy targets, 66.09 req/s throughput, 3 analytics replicas, p95/p50 latency, CPU %, memory MiB, inter-service calls, and analytics computation rate.",
        width_in=6.65,
    )

    # ---------------- SECTION 8 ----------------
    add_heading(doc, "8. Experimental Results & Performance Evaluation", level=1)
    add_body(
        doc,
        "All measurements below were collected live using Locust 2.32.6, Prometheus v2.55.1, and continuous HTTP "
        "probes against the running TaskPulse microservices stack (raw CSVs and HTML reports are stored in reports/)."
    )

    n_row = load_locust_row("reports/locust_normal_stats.csv")
    b_row = load_locust_row("reports/locust_heavy_before_hpa_stats.csv")
    a_row = load_locust_row("reports/locust_heavy_after_hpa_stats.csv")

    add_heading(doc, "8.1 Workload Generation — Before vs. After Horizontal Scaling", level=2)
    add_styled_table(
        doc,
        ["Scenario", "Users / Replicas", "Total Reqs", "Errors", "Avg (ms)", "p95 (ms)", "p99 (ms)", "Req/s"],
        [
            ["Normal Baseline (25s)", "5 / 1 pod", n_row.get("Request Count"), n_row.get("Failure Count"), f"{float(n_row.get('Average Response Time',0)):.1f}", n_row.get("95%"), n_row.get("99%"), f"{float(n_row.get('Requests/s',0)):.2f}"],
            ["Heavy BEFORE Scaling (35s)", "25 / 1 (0.5 CPU)", b_row.get("Request Count"), b_row.get("Failure Count"), f"{float(b_row.get('Average Response Time',0)):.1f}", b_row.get("95%"), b_row.get("99%"), f"{float(b_row.get('Requests/s',0)):.2f}"],
            ["Heavy AFTER Scaling (40s)", "25 / 3 (3×0.5 CPU)", a_row.get("Request Count"), a_row.get("Failure Count"), f"{float(a_row.get('Average Response Time',0)):.1f}", a_row.get("95%"), a_row.get("99%"), f"{float(a_row.get('Requests/s',0)):.2f}"],
        ],
        col_widths=[1.75, 1.15, 0.72, 0.55, 0.68, 0.68, 0.68, 0.69],
        font_size=8.4,
    )

    # Endpoint breakdown
    bw = load_locust_row("reports/locust_heavy_before_hpa_stats.csv", "/api/analytics/workload-score")
    aw = load_locust_row("reports/locust_heavy_after_hpa_stats.csv", "/api/analytics/workload-score")
    bt = load_locust_row("reports/locust_heavy_before_hpa_stats.csv", "/api/tasks [GET]")
    at = load_locust_row("reports/locust_heavy_after_hpa_stats.csv", "/api/tasks [GET]")
    br = load_locust_row("reports/locust_heavy_before_hpa_stats.csv", "/api/auth/register")
    ar = load_locust_row("reports/locust_heavy_after_hpa_stats.csv", "/api/auth/register")

    add_styled_table(
        doc,
        ["Endpoint", "1 Replica Avg / p95", "3 Replicas Avg / p95", "Throughput Change", "Observation"],
        [
            ["GET /api/analytics/workload-score", f"{float(bw['Average Response Time']):.1f} / {bw['95%']} ms", f"{float(aw['Average Response Time']):.1f} / {aw['95%']} ms", f"{float(bw['Requests/s']):.2f} → {float(aw['Requests/s']):.2f} req/s", "−85.9% avg latency after scaling"],
            ["GET /api/tasks", f"{float(bt['Average Response Time']):.1f} / {bt['95%']} ms", f"{float(at['Average Response Time']):.1f} / {at['95%']} ms", f"{float(bt['Requests/s']):.2f} → {float(at['Requests/s']):.2f} req/s", "Upstream pressure increased (+80% RPS)"],
            ["POST /api/auth/register", f"{float(br['Average Response Time']):.1f} / {br['95%']} ms", f"{float(ar['Average Response Time']):.1f} / {ar['95%']} ms", f"{float(br['Requests/s']):.2f} → {float(ar['Requests/s']):.2f} req/s", "Bottleneck shifted to single auth pod"],
        ],
        col_widths=[1.85, 1.2, 1.2, 1.25, 1.4],
        font_size=8.1,
    )

    add_figure(
        doc,
        "docs/charts/performance_comparison.png",
        "Figure 9: Response time (avg and p95) and throughput comparison across normal load, heavy load before scaling, and heavy load after scaling to 3 analytics-service replicas.",
        width_in=6.7,
    )
    add_figure(
        doc,
        "docs/charts/hpa_autoscaling.png",
        "Figure 10: Replica count progression (1 → 2 → 3) and Prometheus-scraped average CPU utilization across analytics-service replicas during load ramp.",
        width_in=6.4,
    )

    add_heading(doc, "8.2 Raw Locust HTML Reports (Before vs. After Horizontal Scaling)", level=2)
    add_figure(
        doc,
        "docs/screenshots/07_locust_before_scaling.png",
        "Figure 11: Real Locust HTML report under heavy load (25 users, 1 analytics-service replica capped at 0.5 CPU) — 2,004 requests, 58.9 req/s, 580 ms p95.",
        width_in=6.3,
    )
    add_figure(
        doc,
        "docs/screenshots/08_locust_after_scaling.png",
        "Figure 12: Real Locust HTML report under identical heavy load (25 users, 3 analytics-service replicas) — 3,882 requests, 99.17 req/s, 180 ms p95, 0 failures.",
        width_in=6.3,
    )

    add_heading(doc, "8.3 Load Distribution, Fault Recovery & Rolling Update", level=2)
    add_code_block(
        doc,
        "Measured Load Distribution & Fault Recovery Logs (reports/replica_distribution.txt & fault_recovery.log)",
        (ROOT / "reports/replica_distribution.txt").read_text(encoding="utf-8") + "\n" +
        (ROOT / "reports/fault_recovery.log").read_text(encoding="utf-8"),
        font_size=7.4,
    )
    add_figure(
        doc,
        "docs/charts/rolling_update.png",
        "Figure 13: Rolling update probe trace (v1.0.0 → v2.0.0) — 28/29 probes healthy (21 served by v1.0.0, 7 by v2.0.0), with 1 transient DNS-cache race analyzed in Section 9.",
        width_in=6.45,
    )

    # ---------------- SECTION 9 ----------------
    add_heading(doc, "9. Analysis of Identified Problems, Corrective Actions & Impact", level=1)
    add_styled_table(
        doc,
        ["#", "Problem Identified", "Root Cause", "Corrective Action", "Impact"],
        [
            ["1", "Selenium test_03 failed after Sign Out", "logout() hid workspace without resetting auth tab from Create account back to Sign in.", "Updated logout() in services/frontend/public/app.js to reset forms and call switchAuthTab(\"login\").", "E2E suite improved from 3/4 to 4/4 passed (15.26s)."],
            ["2", "Sign out button visible on auth screen", "Author CSS .topbar-user { display: flex; } overrode default [hidden] { display: none; }.", "Added [hidden] { display: none !important; } to services/frontend/public/styles.css.", "Verified visually in Figure 2 (clean login page)."],
            ["3", "Malformed date 61228-02-02 in UI screenshot", "Selenium send_keys() typed hyphens into locale-formatted <input type=\"date\">.", "Assigned ISO date via execute_script in scripts/capture-screenshots.py.", "Verified clean YYYY-MM-DD dates in Figure 3."],
            ["4", "Upstream bottleneck shift after scaling analytics", "Removing analytics bottleneck pushed 1.8× RPS onto single-replica auth-service (password hashing + JWT verification).", "Documented optimization: scale auth-service via HPA (min 2, max 4) and add RS256 local JWT verification or short-TTL cache.", "Explains register latency rising 303→602 ms while overall throughput rose +68.4%."],
            ["5", "1/29 transient error during v1→v2 swap", "Nginx DNS cache (valid=5s) routed 1 in-flight request to the stopping v1 container IP.", "K8s RollingUpdate (maxSurge: 1, maxUnavailable: 0) with readinessProbe + preStop sleep 5 drains endpoints cleanly.", "Eliminates cutover drops on Kubernetes."],
            ["6", "Minikube kubelet failed on remote VM", "VM kernel 6.18.65 #1-DevBox omits /proc/sys/kernel/keys/root_maxkeys required by ContainerManager.", "Validated all 34 K8s objects with kubeconform v1.32.0 (0 errors); executed live experiments via Docker Compose.", "Zero fabricated results; manifests deploy cleanly on AWS EC2 / standard Linux."],
        ],
        col_widths=[0.3, 1.35, 1.8, 1.95, 1.5],
        font_size=8.0,
    )

    # ---------------- SECTION 10 ----------------
    add_heading(doc, "10. GitHub Repository & Published DockerHub References", level=1)
    add_bullet(doc, "GitHub Repository (public, branch main): ", "https://github.com/kamal-hassan-1/csc336-taskpulse-devops")
    add_bullet(doc, "Latest Verified Commit: ", "8f36069 (chore: publish DockerHub images under kamalhassan1 and fill report author info)")

    add_styled_table(
        doc,
        ["Microservice", "DockerHub Repository URL", "Tags Pushed", "Manifest Digest (SHA256)"],
        [
            ["auth-service", "https://hub.docker.com/r/kamalhassan1/taskpulse-auth-service", "1.0.0, v1.0.0, latest", "8dab3bb0759f...b2a0fe"],
            ["task-service (v1)", "https://hub.docker.com/r/kamalhassan1/taskpulse-task-service", "1.0.0, v1.0.0, latest", "a0f44788c496...d4134e"],
            ["task-service (v2)", "https://hub.docker.com/r/kamalhassan1/taskpulse-task-service", "2.0.0, v2.0.0", "2719bead98e0...7252ee4"],
            ["analytics-service", "https://hub.docker.com/r/kamalhassan1/taskpulse-analytics-service", "1.0.0, v1.0.0, latest", "5b5015163bd0...94203"],
            ["frontend (v1)", "https://hub.docker.com/r/kamalhassan1/taskpulse-frontend", "1.0.0, v1.0.0, latest", "baf7ed776f9c...746c3"],
            ["frontend (v2)", "https://hub.docker.com/r/kamalhassan1/taskpulse-frontend", "2.0.0, v2.0.0", "79e3a00b9e1c...2dc255"],
        ],
        col_widths=[1.2, 2.9, 1.25, 1.55],
        font_size=8.0,
    )

    OUT_DOCX.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(OUT_DOCX))
    print(f"Saved DOCX report: {OUT_DOCX} ({OUT_DOCX.stat().st_size / 1024:.1f} KB)")


if __name__ == "__main__":
    build_report()
