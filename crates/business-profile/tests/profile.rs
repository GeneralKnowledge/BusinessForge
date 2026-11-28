use business_profile::{ActionKind, Profile, SCHEMA_ID};

const EXAMPLE: &str = include_str!("../../../fixtures/example-profile.json");

fn example() -> Profile {
    Profile::from_json(EXAMPLE).expect("the example profile is valid")
}

fn problems(p: &Profile) -> Vec<String> {
    p.validate()
        .err()
        .unwrap_or_default()
        .iter()
        .map(|p| p.to_string())
        .collect()
}

#[test]
fn example_is_valid_and_round_trips() {
    let p = example();
    assert_eq!(p.schema, SCHEMA_ID);
    let again = serde_json::to_string(&p).unwrap();
    assert_eq!(Profile::from_json(&again).unwrap(), p);
}

#[test]
fn unverified_price_is_not_shown() {
    let p = example();
    assert_eq!(p.services[0].shown_price(), None);
    assert_eq!(p.services[1].shown_price().unwrap().amount, "35.00");
    assert_eq!(p.unverified(), vec!["services[0].price".to_string()]);
}

#[test]
fn every_source_must_resolve() {
    let mut p = example();
    p.sources.remove("s3");
    let found = problems(&p);
    assert!(
        found
            .iter()
            .any(|m| m.starts_with("services[0].name: source \"s3\"")),
        "{found:?}"
    );
}

#[test]
fn live_actions_are_refused() {
    let mut p = example();
    p.actions.book.as_mut().unwrap().kind = ActionKind::Live;
    assert!(problems(&p).iter().any(|m| m.contains("not in version 0")));
}

#[test]
fn a_link_must_be_https() {
    let mut p = example();
    p.actions.book.as_mut().unwrap().value = "http://booking.example".into();
    assert!(problems(&p).iter().any(|m| m.contains("https")));
}

#[test]
fn approved_needs_written_consent() {
    let json = EXAMPLE.replace(r#""status": "concept""#, r#""status": "approved""#);
    let err = Profile::from_json(&json).unwrap_err();
    assert!(err.iter().any(|p| p.path == "preview"));
}

#[test]
fn unknown_fields_are_refused() {
    let json = EXAMPLE.replacen('{', r#"{ "surprise": 1,"#, 1);
    assert!(Profile::from_json(&json).is_err());
}

#[test]
fn bad_values_are_reported_together() {
    let json = EXAMPLE
        .replace("#171717", "black")
        .replace("\"45.00\"", "\"45.5\"")
        .replace("\"17:00\"", "\"08:00\"")
        .replace("images/logo.png", "../logo.png");
    let err = Profile::from_json(&json).unwrap_err();
    let paths: Vec<&str> = err.iter().map(|p| p.path.as_str()).collect();
    assert!(paths.contains(&"branding.primary"), "{paths:?}");
    assert!(paths.contains(&"services[0].price.amount"), "{paths:?}");
    assert!(paths.contains(&"hours[0]"), "{paths:?}");
    assert!(paths.contains(&"branding.logo"), "{paths:?}");
}

#[test]
fn confidence_is_bounded() {
    let json = EXAMPLE.replace("\"confidence\": 0.8", "\"confidence\": 1.8");
    assert!(Profile::from_json(&json).is_err());
}

#[test]
fn committed_schema_is_current() {
    let committed = include_str!("../../../schemas/business-profile.schema.json");
    assert_eq!(
        committed,
        business_profile::json_schema(),
        "regenerate with: cargo run -p business-profile --bin export-schema > schemas/business-profile.schema.json"
    );
}
