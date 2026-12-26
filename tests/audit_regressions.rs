#[allow(dead_code)]
mod support;

use serde_json::Value;
use support::{run, TempDir};

const LONG_PAGE_FILLER: &str = "Background text that names no code and only fills the page.\n";

fn build_dossier(tmp: &TempDir) -> (Value, String) {
    let out = tmp.join("out.dossier");
    let built = run(&[
        "build",
        tmp.join("program").to_str().unwrap(),
        "--out",
        out.to_str().unwrap(),
        "--no-pdftotext",
    ]);
    assert_eq!(built.code, 0, "{}{}", built.stdout, built.stderr);
    let dossier = serde_json::from_str(&std::fs::read_to_string(&out).unwrap()).unwrap();
    (dossier, format!("{}{}", built.stdout, built.stderr))
}

fn items(dossier: &Value) -> &Vec<Value> {
    dossier["items"].as_array().unwrap()
}

fn page_of(dossier: &Value, quoted: &str) -> u64 {
    items(dossier)
        .iter()
        .find(|i| i["quote"].as_str().unwrap().contains(quoted))
        .unwrap_or_else(|| panic!("no item quotes {quoted:?}: {dossier}"))["page"]
        .as_u64()
        .unwrap()
}

#[test]
fn a_quote_is_cited_at_the_page_that_holds_it() {
    let tmp = TempDir::new("quote-page");
    tmp.write("program/scope.md", "# Program\n");
    tmp.write(
        "program/audits/no-headings.txt",
        &format!("Report\n{LONG_PAGE_FILLER}\u{c}{LONG_PAGE_FILLER}\u{c}The settle_rebate helper lets a caller drain vault_shares.\n"),
    );
    tmp.write(
        "program/audits/with-headings.md",
        &format!("## H-01 Rounding\n{LONG_PAGE_FILLER}\u{c}{LONG_PAGE_FILLER}\u{c}The claim_bonus helper double counts bonus_pool.\n"),
    );
    tmp.write(
        "program/known-issues.md",
        "# Known issues\n- first known problem\n\u{c}- the accrue_fees function rounds down\n",
    );
    let (dossier, _) = build_dossier(&tmp);
    assert_eq!(page_of(&dossier, "settle_rebate"), 3);
    assert_eq!(page_of(&dossier, "claim_bonus"), 3);
    assert_eq!(page_of(&dossier, "first known problem"), 1);
    assert_eq!(page_of(&dossier, "accrue_fees"), 2);
}

#[test]
fn a_severity_label_at_the_top_of_a_page_keeps_the_page_break() {
    let tmp = TempDir::new("severity-page");
    tmp.write(
        "program/scope.md",
        "# Rewards\n\u{c}High\nReward: $5,000\n\n# Out of scope\n- Gas optimization\n",
    );
    let (dossier, _) = build_dossier(&tmp);
    assert_eq!(page_of(&dossier, "High: Reward: $5,000"), 2);
    assert_eq!(page_of(&dossier, "Gas optimization"), 2);
}

#[test]
fn a_page_without_lists_is_quoted_without_markup_the_import_added() {
    let tmp = TempDir::new("no-markup");
    tmp.write(
        "program/scope.md",
        "# Notes\nHigh\nThe settle_rebate helper is reviewed by hand before each release.\n",
    );
    let (dossier, _) = build_dossier(&tmp);
    let item = &items(&dossier)[0];
    assert_eq!(item["kind"], "page-section");
    assert!(!item["quote"].as_str().unwrap().contains('#'), "{item}");
    assert!(!item["text"].as_str().unwrap().contains('#'), "{item}");
}

fn kinds_and_texts(dossier: &Value) -> Vec<(String, String)> {
    items(dossier)
        .iter()
        .map(|i| {
            (
                i["kind"].as_str().unwrap().to_string(),
                i["text"].as_str().unwrap().to_string(),
            )
        })
        .collect()
}

fn clauses(page: &str) -> Vec<String> {
    let tmp = TempDir::new("clauses");
    tmp.write("program/scope.md", page);
    let (dossier, _) = build_dossier(&tmp);
    kinds_and_texts(&dossier)
        .into_iter()
        .filter(|(kind, _)| kind == "scope-clause")
        .map(|(_, text)| text)
        .collect()
}

#[test]
fn an_exclusion_heading_covers_its_sub_headings() {
    let tmp = TempDir::new("nested-exclusions");
    tmp.write(
        "program/scope.md",
        "# Program\n## Out of scope\n### Smart contracts\n- Attacks requiring access to privileged addresses\n#### Website\n- Clickjacking\n## In scope\n- src/Vault.sol\n",
    );
    let (dossier, _) = build_dossier(&tmp);
    let clause = &items(&dossier)[0];
    assert_eq!(clause["kind"], "scope-clause");
    assert_eq!(clause["clause_class"], "privileged_role");
    assert_eq!(clause["section"], "Out of scope > Smart contracts");
    assert_eq!(
        kinds_and_texts(&dossier)[1..],
        [
            ("scope-clause".to_string(), "Clickjacking".to_string()),
            ("scope-path".to_string(), "src/Vault.sol".to_string()),
        ]
    );
}

#[test]
fn a_deep_exclusion_heading_ends_the_in_scope_list_above_it() {
    let tmp = TempDir::new("deep-exclusion");
    tmp.write(
        "program/scope.md",
        "### Assets in scope\n- src/Vault.sol\n#### Out of scope\n- src/mocks/Mock.sol\n#### Contracts\n- src/Bank.sol\n",
    );
    let (dossier, _) = build_dossier(&tmp);
    let got = kinds_and_texts(&dossier);
    let got: Vec<(&str, &str)> = got.iter().map(|(k, t)| (k.as_str(), t.as_str())).collect();
    assert_eq!(
        got,
        [
            ("scope-path", "src/Vault.sol"),
            ("scope-clause", "src/mocks/Mock.sol"),
            ("scope-path", "src/Bank.sol"),
        ]
    );
}

#[test]
fn an_in_scope_sub_heading_is_not_excluded() {
    assert_eq!(
        clauses("# Exclusions and rules\n- Phishing\n## Assets in scope\n- src/Vault.sol\n## Rules\n- Spam\n"),
        ["Phishing", "Spam"]
    );
    let tmp = TempDir::new("title-exclusions");
    tmp.write(
        "program/scope.md",
        "# Rules and exclusions\n## Rewards\n- High: $5,000\n### Out of scope\n- Phishing\n#### In scope\n- src/Vault.sol\n",
    );
    let (dossier, _) = build_dossier(&tmp);
    let got = kinds_and_texts(&dossier);
    let got: Vec<(&str, &str)> = got.iter().map(|(k, t)| (k.as_str(), t.as_str())).collect();
    assert_eq!(
        got,
        [
            ("payout-tier", "High: $5,000"),
            ("scope-clause", "Phishing"),
            ("scope-path", "src/Vault.sol"),
        ]
    );
}

#[test]
fn exclusions_are_read_from_ordered_lists_and_paragraphs() {
    assert_eq!(
        clauses("## Out of scope\n1. Phishing\n2) Gas optimization\n   and code style\n+ Spam\n"),
        ["Phishing", "Gas optimization and code style", "Spam"]
    );
    assert_eq!(
        clauses("## Out of scope\nThe following are excluded:\n\nAttacks by a privileged\nrole.\n\n| Class |\n| --- |\n| Phishing |\n"),
        ["Attacks by a privileged role.", "| Class |", "| Phishing |"]
    );
}

fn check(tmp: &TempDir, finding: &str) -> (String, Value) {
    build_dossier(tmp);
    let finding = tmp.write("finding.md", finding);
    let dossier = tmp.join("out.dossier");
    let args = [
        "check",
        finding.to_str().unwrap(),
        "--dossier",
        dossier.to_str().unwrap(),
    ];
    let text = run(&args);
    assert_eq!(text.code, 0, "{}", text.stderr);
    let json = run(&[&args[..], &["--json"]].concat());
    assert_eq!(json.code, 0, "{}", json.stderr);
    (text.stdout, serde_json::from_str(&json.stdout).unwrap())
}

fn note<'a>(report: &'a Value, start: &str) -> Vec<&'a str> {
    report["notes"]
        .as_array()
        .unwrap()
        .iter()
        .filter_map(Value::as_str)
        .filter(|n| n.starts_with(start))
        .collect()
}

#[test]
fn a_front_running_finding_is_shown_the_front_running_clause() {
    let tmp = TempDir::new("front-running");
    tmp.write(
        "program/scope.md",
        "## Out of scope\n- Vulnerabilities exploitable through front-running only\n",
    );
    let (_, report) = check(
        &tmp,
        "# Reveal\n\nAny user can steal the reveal by front-running it.\n",
    );
    assert_eq!(report["exclusions"][0]["clause_class"], "front_run_only");
}

#[test]
fn a_scope_entry_with_markup_or_a_description_still_names_its_path() {
    let tmp = TempDir::new("scope-entry");
    tmp.write(
        "program/scope.md",
        "## In scope\n- `src/Vault.sol` - the main vault\n- `lib/`\n- src/core (all files)\n",
    );
    let (_, report) = check(
        &tmp,
        "# Bug\n\nSee src/Vault.sol, lib/Math.sol, src/core/Bank.sol and src/other/Skim.sol.\n",
    );
    let g3 = note(&report, "G3 scope:").join("\n");
    assert!(
        g3.contains("scoped code: src/Vault.sol, lib/Math.sol, src/core/Bank.sol"),
        "{g3}"
    );
    assert!(g3.contains("it also cites src/other/Skim.sol -"), "{g3}");
}

#[test]
fn a_cited_path_in_the_out_of_scope_list_is_reported() {
    let tmp = TempDir::new("excluded-path");
    tmp.write(
        "program/scope.md",
        "## In scope\n- src/\n## Out of scope\n- src/mocks/ and test helpers\n- Gas griefing and/or spam\n",
    );
    let (_, report) = check(
        &tmp,
        "# Bug\n\nThe bug is in src/mocks/MockVault.sol, reached from src/Vault.sol.\n",
    );
    let g3 = note(&report, "G3 scope:").join("\n");
    assert!(
        g3.contains("an exclusion names the cited src/mocks/MockVault.sol: \"src/mocks/ and test helpers\" (scope.md p.1)"),
        "{g3}"
    );
    assert!(g3.contains("scoped code: src/Vault.sol"), "{g3}");
    assert!(!g3.contains("scoped code: src/mocks"), "{g3}");
}

#[test]
fn a_dossier_without_exclusions_says_the_check_did_not_run() {
    let tmp = TempDir::new("no-clauses");
    tmp.write(
        "program/audits/report.md",
        "## H-01 settle_rebate rounds down\nThe settle_rebate helper rounds down.\n",
    );
    let (text, report) = check(&tmp, "# Bug\n\nThe admin can drain it.\n");
    assert!(
        text.contains("IS IT EXCLUDED?       not checked: no exclusion clause was indexed"),
        "{text}"
    );
    assert_eq!(
        note(&report, "G2 exclusion:"),
        ["G2 exclusion: no exclusion clause was indexed from the program page, so exclusion was not checked"]
    );
}

#[test]
fn clauses_that_are_not_compared_are_counted() {
    let tmp = TempDir::new("uncompared");
    tmp.write(
        "program/scope.md",
        "## Out of scope\n- Gas optimization\n- Purple elephants\n",
    );
    let (_, report) = check(&tmp, "# Bug\n\nThe admin can drain it.\n");
    let g2 = note(&report, "G2 exclusion:");
    assert_eq!(g2.len(), 1);
    assert!(
        g2[0].contains("1 of 2 indexed exclusion clause(s)"),
        "{g2:?}"
    );
}

#[test]
fn an_unstated_or_conflicting_floor_gives_no_payout_result() {
    for status in ["unstated", "conflicting"] {
        let tmp = TempDir::new("floor-status");
        tmp.write("program/scope.md", "## Rewards\n- Medium: $500\n");
        tmp.write(
            "program/program.yaml",
            &format!("id: demo\npayout:\n  tier_shape: medium_and_above\n  floor_status: {status}\n  source_url: https://example.invalid/rewards\n"),
        );
        let (text, report) = check(&tmp, "# Bug\n\nSeverity: High\n");
        assert!(report["payout"]["payable"].is_null(), "{report}");
        assert!(text.contains(status), "{text}");
    }
}

#[test]
fn an_input_that_was_not_read_is_named() {
    let tmp = TempDir::new("unread");
    tmp.write("program/scope.md", "## Out of scope\n- Phishing\n");
    tmp.write("program/known-issues.html", "<li>known</li>");
    tmp.write("program/audits/report.html", "<h2>H-01 Drain</h2>");
    tmp.write("program/audits/deep/report.docx", "x");
    tmp.write("program/audits/empty.md", "# Audit\n");
    tmp.write("program/audits/logo.png", "x");
    tmp.write("program/pages/rewards.pdf", "x");
    let (_, output) = build_dossier(&tmp);
    for unread in [
        "known-issues.html was not read",
        "audits/report.html was not read",
        "audits/deep/report.docx was not read",
        "pages/rewards.pdf was not read",
        "audits/empty.md gave no item",
    ] {
        assert!(output.contains(unread), "{unread}: {output}");
    }
    assert!(!output.contains("logo.png"), "{output}");
}

#[test]
fn a_scraped_pdf_says_its_page_numbers_are_not_real() {
    let tmp = TempDir::new("scraped-pdf");
    tmp.write("program/scope.md", "## Out of scope\n- Phishing\n");
    tmp.write(
        "program/audits/report.pdf",
        "%PDF-1.4\n/Type /Page BT (Page one names nothing that a finding could match here) Tj ET\n/Type /Page BT (The settle_rebate helper rounds down) Tj ET\n",
    );
    let (_, output) = build_dossier(&tmp);
    assert!(
        output.contains("audits/report.pdf was read by the built-in PDF scrape"),
        "{output}"
    );
}

fn utf16_le_with_mark(text: &str) -> Vec<u8> {
    let mut bytes = vec![0xFF, 0xFE];
    bytes.extend(text.encode_utf16().flat_map(u16::to_le_bytes));
    bytes
}

#[test]
fn a_utf16_file_from_a_windows_redirect_is_read() {
    let tmp = TempDir::new("utf16");
    tmp.write_bytes(
        "program/scope.md",
        &utf16_le_with_mark(
            "## Out of scope\r\n- Attacks requiring access to privileged addresses\r\n",
        ),
    );
    build_dossier(&tmp);
    let finding = tmp.write_bytes(
        "finding.md",
        &utf16_le_with_mark("# Bug\r\n\r\nThe admin can drain it.\r\n"),
    );
    let checked = run(&[
        "check",
        finding.to_str().unwrap(),
        "--dossier",
        tmp.join("out.dossier").to_str().unwrap(),
        "--json",
    ]);
    let report: Value = serde_json::from_str(&checked.stdout).expect(&checked.stderr);
    assert_eq!(report["exclusions"][0]["clause_class"], "privileged_role");
}

#[test]
fn paths_are_not_counted_as_symbols_when_nothing_ranks() {
    let tmp = TempDir::new("paths-only");
    tmp.write("program/scope.md", "## Out of scope\n- Phishing\n");
    let (text, _) = check(
        &tmp,
        "# Bug\n\nsettle_rebate in src/Vault.sol and src/Bank.sol is wrong.\n",
    );
    assert!(
        text.contains("nothing ranked (the finding names fewer than 2 symbol identifiers)"),
        "{text}"
    );
}
