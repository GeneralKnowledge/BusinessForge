//! Checks profiles against every version-0 rule, the ones the JSON Schema can't
//! express included. Prints each problem and the values still to review.
//!
//!     cargo run -p business-profile --bin validate-profile -- pack/profile.json

use std::process::ExitCode;

use business_profile::Profile;

fn main() -> ExitCode {
    let paths: Vec<String> = std::env::args().skip(1).collect();
    if paths.is_empty() {
        eprintln!("usage: validate-profile <profile.json>...");
        return ExitCode::from(2);
    }
    let mut ok = true;
    for path in &paths {
        let json = match std::fs::read_to_string(path) {
            Ok(j) => j,
            Err(e) => {
                eprintln!("{path}: can't read: {e}");
                ok = false;
                continue;
            }
        };
        match Profile::from_json(&json) {
            Ok(p) => {
                let todo = p.unverified();
                println!("{path}: valid, {} values to review", todo.len());
                for t in todo {
                    println!("  review {t}");
                }
            }
            Err(problems) => {
                ok = false;
                for p in problems {
                    eprintln!("{path}: {p}");
                }
            }
        }
    }
    if ok {
        ExitCode::SUCCESS
    } else {
        ExitCode::FAILURE
    }
}
