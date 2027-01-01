//! Rust side of chadselect-py/tests/compare.py. Read the exact Python fixtures
//! from stdin. Keep document setup, validation and JSON I/O outside the timer.

use chadselect::ChadSelect;
use serde_json::{json, Value};
use std::{io, time::Instant};

fn main() {
    let input: Value = serde_json::from_reader(io::stdin().lock()).unwrap();
    let mut rows = Vec::new();
    for task in input["tasks"].as_array().unwrap() {
        let content = task["content"].as_str().unwrap();
        let index = task["index"].as_i64().unwrap() as i32;
        let query = task["query"].as_str().unwrap();
        let load = || {
            let mut doc = ChadSelect::new();
            match task["kind"].as_str().unwrap() {
                "html" => doc.add_html(content.to_owned()),
                "json" => doc.add_json(content.to_owned()),
                "text" => doc.add_text(content.to_owned()),
                kind => panic!("Unknown fixture type {kind}"),
            }
            doc
        };

        let doc = load();
        let expected = doc.query(index, query);
        let measure = |doc: &ChadSelect| {
            let start = Instant::now();
            let values = doc.query(index, query);
            let ns = start.elapsed().as_nanos();
            assert_eq!(values, expected, "{query}");
            ns
        };
        let fresh: Vec<_> = (0..input["fresh"].as_u64().unwrap())
            .map(|_| measure(&load()))
            .collect();
        let warm: Vec<_> = (0..input["warm"].as_u64().unwrap())
            .map(|_| measure(&doc))
            .collect();
        rows.push(json!({"values": expected, "fresh": fresh, "warm": warm}));
    }
    println!("{}", json!(rows));
}
