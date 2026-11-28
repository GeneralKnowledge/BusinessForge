//! Writes the profile's JSON Schema to stdout, or checks the committed copy.
//!
//!     cargo run -p business-profile --bin export-schema > schemas/business-profile.schema.json
//!     cargo run -p business-profile --bin export-schema -- --check schemas/business-profile.schema.json

use std::process::ExitCode;

fn main() -> ExitCode {
    let schema = business_profile::json_schema();
    let args: Vec<String> = std::env::args().skip(1).collect();
    match args.as_slice() {
        [] => {
            print!("{schema}");
            ExitCode::SUCCESS
        }
        [flag, path] if flag == "--check" => match std::fs::read_to_string(path) {
            Ok(committed) if committed == schema => ExitCode::SUCCESS,
            Ok(_) => {
                eprintln!("{path} is out of date; regenerate it with export-schema");
                ExitCode::FAILURE
            }
            Err(e) => {
                eprintln!("can't read {path}: {e}");
                ExitCode::FAILURE
            }
        },
        _ => {
            eprintln!("usage: export-schema [--check <path>]");
            ExitCode::from(2)
        }
    }
}
