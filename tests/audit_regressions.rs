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
