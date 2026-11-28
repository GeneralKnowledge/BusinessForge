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
        .replace("\"17:00\"", "\"09:00\"")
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

#[test]
fn urls_need_a_host() {
    let mut p = example();
    p.actions.book.as_mut().unwrap().value = "https://".into();
    p.sources.get_mut("s1").unwrap().url = "http://".into();
    let found = problems(&p);
    assert!(
        found.iter().any(|m| m.starts_with("actions.book")),
        "{found:?}"
    );
    assert!(
        found.iter().any(|m| m.starts_with("sources.s1")),
        "{found:?}"
    );
}

#[test]
fn timestamps_are_real_dates() {
    let mut p = example();
    p.sources.get_mut("s1").unwrap().fetched = "2026-11-28T10:00:00.123Z".into();
    assert!(p.validate().is_ok());
    for bad in [
        "2026-99-99T99:99:99Z",
        "2026-02-29T10:00:00Z",
        "2026-11-28T10:00:00+01:00",
        "2026-11-28T10:00:00.Z",
    ] {
        p.sources.get_mut("s1").unwrap().fetched = bad.into();
        assert!(p.validate().is_err(), "{bad} should be refused");
    }
}

#[test]
fn overnight_hours_are_allowed() {
    let json = EXAMPLE.replace(
        "\"09:00\", \"closes\": \"17:00\"",
        "\"22:00\", \"closes\": \"02:00\"",
    );
    assert!(Profile::from_json(&json).is_ok());
}

#[test]
fn contact_and_email_shapes() {
    let mut p = example();
    p.actions.book.as_mut().unwrap().kind = business_profile::ActionKind::Contact;
    p.actions.book.as_mut().unwrap().value = "tel:+44 1506 000000".into();
    assert!(p.validate().is_ok());
    p.actions.book.as_mut().unwrap().value = "tel:+44 1506 000000;ext=12".into();
    assert!(p.validate().is_ok());
    p.actions.book.as_mut().unwrap().value = "tel:+44 1506 000000;ext=".into();
    assert!(p.validate().is_err());
    p.actions.book.as_mut().unwrap().value = "tel:call us".into();
    assert!(p.validate().is_err());
    let json = EXAMPLE.replace("hello@example.com", "hello@example");
    assert!(Profile::from_json(&json).is_err());
}

#[test]
fn midnight_is_only_a_closing_time() {
    let json = EXAMPLE.replace(
        "\"09:00\", \"closes\": \"17:00\"",
        "\"24:00\", \"closes\": \"02:00\"",
    );
    assert!(Profile::from_json(&json).is_err());
    let json = EXAMPLE.replace("\"closes\": \"17:00\"", "\"closes\": \"24:00\"");
    assert!(Profile::from_json(&json).is_ok());
}

#[test]
fn currency_must_be_a_real_code() {
    assert!(business_profile::CURRENCIES.windows(2).all(|w| w[0] < w[1]));
    let mut p = example();
    let price = p.services[1].price.as_mut().unwrap();
    price.value.currency = "ABC".into();
    assert!(problems(&p).iter().any(|m| m.contains("ISO 4217")));
    p.services[1].price.as_mut().unwrap().value.currency = "EUR".into();
    assert!(problems(&p).is_empty());
}

fn with_products(products: serde_json::Value) -> Profile {
    let mut v: serde_json::Value = serde_json::from_str(EXAMPLE).unwrap();
    v["products"] = products;
    serde_json::from_value(v).expect("products parse")
}

fn shirt() -> serde_json::Value {
    serde_json::json!({
        "name": {"value": "Wool scarf", "source": "s1", "method": "feed", "verified": false},
        "price": {"value": {"amount": "24.00", "currency": "GBP"}, "source": "s1", "method": "feed", "verified": false},
        "images": [{"value": "images/products/scarf.jpg", "source": "s1", "method": "feed", "verified": false}],
        "url": {"value": "https://example.com/products/wool-scarf", "source": "s1", "method": "feed", "verified": false},
        "available": {"value": true, "source": "s1", "method": "feed", "verified": false}
    })
}

#[test]
fn products_are_checked_and_unverified_until_a_person_says() {
    let p = with_products(serde_json::json!([shirt()]));
    assert_eq!(problems(&p), Vec::<String>::new());
    assert_eq!(p.products[0].shown_price(), None);
    let unverified = p.unverified();
    assert!(
        unverified.contains(&"products[0].name".to_string()),
        "{unverified:?}"
    );
    assert!(
        unverified.contains(&"products[0].price".to_string()),
        "{unverified:?}"
    );
    // A profile with no products still writes no `products` key.
    assert!(!serde_json::to_string(&example())
        .unwrap()
        .contains("products"));
}

#[test]
fn bad_product_values_are_reported() {
    let mut bad = shirt();
    bad["price"]["value"]["amount"] = "24.999".into();
    bad["images"][0]["value"] = "../escape.jpg".into();
    bad["url"]["value"] = "http://example.com/products/x".into();
    let p = with_products(serde_json::json!([bad]));
    let found = problems(&p);
    for path in [
        "products[0].price.amount",
        "products[0].images[0]",
        "products[0].url",
    ] {
        assert!(
            found.iter().any(|m| m.starts_with(path)),
            "{path}: {found:?}"
        );
    }
}

#[test]
fn product_count_is_capped() {
    let many: Vec<_> = (0..=business_profile::MAX_PRODUCTS)
        .map(|_| shirt())
        .collect();
    let p = with_products(serde_json::Value::Array(many));
    assert!(problems(&p).iter().any(|m| m.starts_with("products:")));
}

#[test]
fn variants_tags_and_updated_time_are_checked() {
    let mut item = shirt();
    item["product_type"] = serde_json::json!({"value": "Scarves", "source": "s1", "method": "feed", "verified": false});
    item["tags"] =
        serde_json::json!([{"value": "wool", "source": "s1", "method": "feed", "verified": false}]);
    item["updated"] = serde_json::json!({"value": "2026-11-20T10:00:00Z", "source": "s1", "method": "feed", "verified": false});
    item["variants"] = serde_json::json!([{
        "name": {"value": "Navy", "source": "s1", "method": "feed", "verified": false},
        "price": {"value": {"amount": "24.00", "currency": "GBP"}, "source": "s1", "method": "feed", "verified": false},
        "available": {"value": false, "source": "s1", "method": "feed", "verified": false}
    }]);
    let p = with_products(serde_json::json!([item.clone()]));
    assert_eq!(problems(&p), Vec::<String>::new());
    assert!(p
        .unverified()
        .contains(&"products[0].variants[0].price".to_string()));
    assert_eq!(p.products[0].variants[0].shown_price(), None);

    item["updated"]["value"] = "2026-11-20 10:00".into();
    let p = with_products(serde_json::json!([item]));
    assert!(problems(&p)
        .iter()
        .any(|m| m.starts_with("products[0].updated")));
}

#[test]
fn theme_tokens_are_checked() {
    let mut v: serde_json::Value = serde_json::from_str(EXAMPLE).unwrap();
    let f = |value: serde_json::Value| serde_json::json!({"value": value, "source": "s1", "method": "css", "verified": false});
    v["branding"]["background"] = f("#FFFFFF".into());
    v["branding"]["text"] = f("#121212".into());
    v["branding"]["heading_font"] = f(serde_json::json!({"family": "Assistant", "style": "sans"}));
    v["branding"]["corner_radius"] = f(8.into());
    v["branding"]["theme"] = f("Dawn 15.0.0".into());
    let p: Profile = serde_json::from_value(v.clone()).unwrap();
    assert_eq!(problems(&p), Vec::<String>::new());
    assert!(p
        .unverified()
        .contains(&"branding.heading_font".to_string()));

    v["branding"]["text"] = f("black".into());
    v["branding"]["corner_radius"] = f(200.into());
    let p: Profile = serde_json::from_value(v).unwrap();
    let found = problems(&p);
    assert!(
        found.iter().any(|m| m.starts_with("branding.text")),
        "{found:?}"
    );
    assert!(
        found
            .iter()
            .any(|m| m.starts_with("branding.corner_radius")),
        "{found:?}"
    );
}
