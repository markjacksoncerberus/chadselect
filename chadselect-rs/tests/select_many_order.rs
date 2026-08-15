//! `select_many` order guarantees: results are deduplicated first-occurrence
//! and returned in encounter order — queries in the order given, and within a
//! query the engine's natural order (document order for CSS/XPath, array order
//! for JMESPath, scan order for Regex).

use chadselect::ChadSelect;

fn strs(v: &[&str]) -> Vec<String> {
    v.iter().map(|s| s.to_string()).collect()
}

const GALLERY: &str = r#"
    <div class="gallery">
        <img src="https://cdn.example.com/v1/photo_3.jpg">
        <img src="https://cdn.example.com/v1/photo_1.jpg">
        <img src="https://cdn.example.com/v1/photo_2.jpg">
        <img src="https://cdn.example.com/v1/photo_1.jpg">
    </div>
"#;

#[test]
fn css_results_keep_document_order() {
    let mut cs = ChadSelect::new();
    cs.add_html(GALLERY.to_string());

    let r = cs.select_many(vec![(-1, "css:.gallery img >> get-attr('src')")]);
    assert_eq!(
        r,
        strs(&[
            "https://cdn.example.com/v1/photo_3.jpg",
            "https://cdn.example.com/v1/photo_1.jpg",
            "https://cdn.example.com/v1/photo_2.jpg",
        ])
    );
}

#[test]
fn xpath_results_keep_document_order() {
    let mut cs = ChadSelect::new();
    cs.add_html(GALLERY.to_string());

    let r = cs.select_many(vec![(-1, "xpath://div[@class='gallery']/img/@src")]);
    assert_eq!(
        r,
        strs(&[
            "https://cdn.example.com/v1/photo_3.jpg",
            "https://cdn.example.com/v1/photo_1.jpg",
            "https://cdn.example.com/v1/photo_2.jpg",
        ])
    );
}

#[test]
fn json_results_keep_array_order() {
    let mut cs = ChadSelect::new();
    cs.add_json(r#"{"photos": ["c.jpg", "a.jpg", "b.jpg", "a.jpg"]}"#.to_string());

    let r = cs.select_many(vec![(-1, "json:photos")]);
    assert_eq!(r, strs(&["c.jpg", "a.jpg", "b.jpg"]));
}

#[test]
fn regex_results_keep_scan_order() {
    let mut cs = ChadSelect::new();
    cs.add_text("zeta alpha beta alpha".to_string());

    let r = cs.select_many(vec![(-1, r"(\w+)")]);
    assert_eq!(r, strs(&["zeta", "alpha", "beta"]));
}

#[test]
fn queries_union_in_given_order_first_occurrence_wins() {
    let mut cs = ChadSelect::new();
    cs.add_html(
        r#"
        <span class="b">Beta</span>
        <span class="a">Alpha</span>
        <span class="b">Alpha</span>
    "#
        .to_string(),
    );

    // Query order (.b then .a) dictates output order, not document position of
    // .a; the duplicate "Alpha" from .b keeps its first slot.
    let r = cs.select_many(vec![(-1, "css:.b"), (-1, "css:.a")]);
    assert_eq!(r, strs(&["Beta", "Alpha"]));
}

#[test]
fn multi_document_results_keep_content_add_order() {
    let mut cs = ChadSelect::new();
    cs.add_html(r#"<img class="p" src="second_doc_never_first.jpg">"#.to_string());
    cs.add_html(r#"<img class="p" src="zzz_last.jpg">"#.to_string());

    let r = cs.select_many(vec![(-1, "css:img.p >> get-attr('src')")]);
    assert_eq!(r, strs(&["second_doc_never_first.jpg", "zzz_last.jpg"]));
}

#[test]
fn select_many_where_keeps_order_after_filtering() {
    let mut cs = ChadSelect::new();
    cs.add_text("9 0 42 0 7".to_string());

    let r = cs.select_many_where(vec![(-1, r"(\d+)")], |s| s != "0");
    assert_eq!(r, strs(&["9", "42", "7"]));
}
