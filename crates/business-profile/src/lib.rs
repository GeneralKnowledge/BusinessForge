//! The business profile, version 0.
//!
//! One JSON document per business. Every value carries where it came from
//! (`source`, an id in [`Profile::sources`]), how it was found (`method`) and
//! whether a person has checked it (`verified`). The extractor writes it, a
//! person reviews it, and the iPhone preview reads it.
//!
//! The rules live here, in [`Profile::validate`], so the extractor (through the
//! exported JSON Schema plus this check) and the phone agree on what a valid
//! profile is. See `docs/spec.md`.

use std::collections::BTreeMap;

use schemars::JsonSchema;
use serde::{Deserialize, Serialize};

/// The `schema` value every version-0 profile carries.
pub const SCHEMA_ID: &str = "business-profile/0";

/// Longest name, tagline or title, in characters.
pub const MAX_SHORT_TEXT: usize = 120;
/// Longest description or note, in characters.
pub const MAX_LONG_TEXT: usize = 2000;
/// Most products one profile carries: a shop's range, not its whole catalogue.
/// Most tags and variants kept for one product.
pub const MAX_TAGS: usize = 20;
pub const MAX_VARIANTS: usize = 100;
pub const MAX_PRODUCT_IMAGES: usize = 6;
pub const MAX_PRODUCTS: usize = 60;

/// One business, as the preview will show it.
#[derive(Debug, Clone, PartialEq, Serialize, Deserialize, JsonSchema)]
#[serde(deny_unknown_fields)]
pub struct Profile {
    /// Always `business-profile/0` for this version.
    pub schema: String,
    /// A stable, lowercase id made of letters, digits and dashes.
    pub id: String,
    pub category: Category,
    pub name: Field<String>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub tagline: Option<Field<String>>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub description: Option<Field<String>>,
    #[serde(default)]
    pub branding: Branding,
    #[serde(default)]
    pub services: Vec<Service>,
    /// What a shop sells, from its own online store.
    #[serde(default, skip_serializing_if = "Vec::is_empty")]
    pub products: Vec<Product>,
    #[serde(default)]
    pub contact: Contact,
    /// Opening hours, one entry per period.
    #[serde(default)]
    pub hours: Vec<Field<OpeningPeriod>>,
    #[serde(default)]
    pub actions: Actions,
    /// Every page or file a value came from, by id.
    pub sources: BTreeMap<String, Source>,
    pub preview: Preview,
}

/// The kind of business. It picks the template's vocabulary and optional screens.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize, JsonSchema)]
#[serde(rename_all = "snake_case")]
pub enum Category {
    RidingSchool,
    HairAndBeauty,
    Trades,
    ProfessionalServices,
    /// A shop that sells goods, usually through its own online store.
    Shop,
    Other,
}

/// A value with its provenance.
#[derive(Debug, Clone, PartialEq, Serialize, Deserialize, JsonSchema)]
#[serde(deny_unknown_fields)]
pub struct Field<T> {
    pub value: T,
    /// An id in [`Profile::sources`].
    pub source: String,
    pub method: Method,
    /// The extractor's confidence, 0 to 1. Not a calibrated probability.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub confidence: Option<f64>,
    /// True only once a person has checked the value.
    #[serde(default)]
    pub verified: bool,
}

/// How a value was found.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize, JsonSchema)]
#[serde(rename_all = "snake_case")]
pub enum Method {
    /// schema.org JSON-LD on the page.
    Jsonld,
    /// Open Graph or other meta tags.
    Meta,
    /// Read from the page's HTML.
    Html,
    /// Read from a stylesheet or the web manifest.
    Css,
    /// Filled in by a language model from page text.
    Llm,
    /// A store's own public product feed, such as a Shopify store's
    /// `products.json`.
    Feed,
    /// Typed in by a person.
    Manual,
}

#[derive(Debug, Clone, Default, PartialEq, Serialize, Deserialize, JsonSchema)]
#[serde(deny_unknown_fields)]
pub struct Branding {
    /// `#RRGGBB`.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub primary: Option<Field<String>>,
    /// `#RRGGBB`.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub accent: Option<Field<String>>,
    /// A path inside the profile pack, such as `images/logo.png`.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub logo: Option<Field<String>>,
    /// A path inside the profile pack.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub hero: Option<Field<String>>,
    /// The page's background colour, `#RRGGBB`.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub background: Option<Field<String>>,
    /// The body text colour, `#RRGGBB`.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub text: Option<Field<String>>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub heading_font: Option<Field<Font>>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub body_font: Option<Field<Font>>,
    /// Corner radius of buttons and cards, in points (0 to 64).
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub corner_radius: Option<Field<u32>>,
    /// The site's theme as it names itself, such as "Dawn 15.0.0", for the reviewer.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub theme: Option<Field<String>>,
}

/// A typeface as the site names it, and its broad style, which is what the
/// preview matches to a system face. The font files themselves are never copied.
#[derive(Debug, Clone, PartialEq, Serialize, Deserialize, JsonSchema)]
#[serde(deny_unknown_fields)]
pub struct Font {
    pub family: String,
    pub style: FontStyle,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize, JsonSchema)]
#[serde(rename_all = "snake_case")]
pub enum FontStyle {
    Sans,
    Serif,
    Rounded,
    Mono,
}

#[derive(Debug, Clone, PartialEq, Serialize, Deserialize, JsonSchema)]
#[serde(deny_unknown_fields)]
pub struct Service {
    pub name: Field<String>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub price: Option<Field<Price>>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub duration_minutes: Option<Field<u32>>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub notes: Option<Field<String>>,
}

impl Service {
    /// The price the preview may show: only a verified one.
    pub fn shown_price(&self) -> Option<&Price> {
        self.price.as_ref().filter(|p| p.verified).map(|p| &p.value)
    }
}

/// One thing a shop sells.
#[derive(Debug, Clone, PartialEq, Serialize, Deserialize, JsonSchema)]
#[serde(deny_unknown_fields)]
pub struct Product {
    pub name: Field<String>,
    /// The lowest price it sells at (the cheapest variant).
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub price: Option<Field<Price>>,
    /// Its photos, as paths inside the pack such as `images/products/1-1.jpg`;
    /// the first is the main one.
    #[serde(default, skip_serializing_if = "Vec::is_empty")]
    pub images: Vec<Field<String>>,
    /// Its page on the shop's own store, https.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub url: Option<Field<String>>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub description: Option<Field<String>>,
    /// Whether the store offers it for sale now (any variant). Not the
    /// same as having stock: a store can sell with none in hand.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub available: Option<Field<bool>>,
    /// How many the store holds, across variants. Only a merchant-authorised
    /// connection knows it; a public catalogue leaves it empty.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub inventory_quantity: Option<Field<i64>>,
    /// The store's own grouping, such as "Saddle pads".
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub product_type: Option<Field<String>>,
    #[serde(default, skip_serializing_if = "Vec::is_empty")]
    pub tags: Vec<Field<String>>,
    /// The sizes, colours or other options it comes in, as the store lists them.
    #[serde(default, skip_serializing_if = "Vec::is_empty")]
    pub variants: Vec<Variant>,
    /// When the store last changed it, RFC 3339 in UTC. With the source's
    /// `fetched` time it says how current the product is.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub updated: Option<Field<String>>,
}

/// One option of a product: "Full / Navy".
#[derive(Debug, Clone, PartialEq, Serialize, Deserialize, JsonSchema)]
#[serde(deny_unknown_fields)]
pub struct Variant {
    pub name: Field<String>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub price: Option<Field<Price>>,
    /// Whether the store offers this option for sale now.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub available: Option<Field<bool>>,
    /// Stock of this option; merchant-authorised connections only.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub inventory_quantity: Option<Field<i64>>,
}

impl Variant {
    /// The price the preview may show: only a verified one.
    pub fn shown_price(&self) -> Option<&Price> {
        self.price.as_ref().filter(|p| p.verified).map(|p| &p.value)
    }
}

impl Product {
    /// The price the preview may show: only a verified one.
    pub fn shown_price(&self) -> Option<&Price> {
        self.price.as_ref().filter(|p| p.verified).map(|p| &p.value)
    }
}

/// A price as written on the site. The amount is kept as text so nothing is
/// rounded on the way through.
/// Current ISO 4217 currency codes (the list as amended to 2025), sorted. Precious
/// metals, testing and "no currency" codes are left out: no service is priced in them.
/// The extractor keeps a copy, which its tests compare against this list.
pub const CURRENCIES: &[&str] = &[
    "AED", "AFN", "ALL", "AMD", "AOA", "ARS", "AUD", "AWG", "AZN", "BAM", "BBD", "BDT", "BHD",
    "BIF", "BMD", "BND", "BOB", "BOV", "BRL", "BSD", "BTN", "BWP", "BYN", "BZD", "CAD", "CDF",
    "CHE", "CHF", "CHW", "CLF", "CLP", "CNY", "COP", "COU", "CRC", "CUP", "CVE", "CZK", "DJF",
    "DKK", "DOP", "DZD", "EGP", "ERN", "ETB", "EUR", "FJD", "FKP", "GBP", "GEL", "GHS", "GIP",
    "GMD", "GNF", "GTQ", "GYD", "HKD", "HNL", "HTG", "HUF", "IDR", "ILS", "INR", "IQD", "IRR",
    "ISK", "JMD", "JOD", "JPY", "KES", "KGS", "KHR", "KMF", "KPW", "KRW", "KWD", "KYD", "KZT",
    "LAK", "LBP", "LKR", "LRD", "LSL", "LYD", "MAD", "MDL", "MGA", "MKD", "MMK", "MNT", "MOP",
    "MRU", "MUR", "MVR", "MWK", "MXN", "MXV", "MYR", "MZN", "NAD", "NGN", "NIO", "NOK", "NPR",
    "NZD", "OMR", "PAB", "PEN", "PGK", "PHP", "PKR", "PLN", "PYG", "QAR", "RON", "RSD", "RUB",
    "RWF", "SAR", "SBD", "SCR", "SDG", "SEK", "SGD", "SHP", "SLE", "SOS", "SRD", "SSP", "STN",
    "SVC", "SYP", "SZL", "THB", "TJS", "TMT", "TND", "TOP", "TRY", "TTD", "TWD", "TZS", "UAH",
    "UGX", "USD", "USN", "UYI", "UYU", "UYW", "UZS", "VED", "VES", "VND", "VUV", "WST", "XAF",
    "XCD", "XCG", "XOF", "XPF", "YER", "ZAR", "ZMW", "ZWG",
];

#[derive(Debug, Clone, PartialEq, Serialize, Deserialize, JsonSchema)]
#[serde(deny_unknown_fields)]
pub struct Price {
    /// Digits with an optional point and two decimals, such as `45.00`.
    pub amount: String,
    /// A current ISO 4217 currency code, such as `GBP` (see [`CURRENCIES`]).
    pub currency: String,
}

#[derive(Debug, Clone, Default, PartialEq, Serialize, Deserialize, JsonSchema)]
#[serde(deny_unknown_fields)]
pub struct Contact {
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub phone: Option<Field<String>>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub email: Option<Field<String>>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub address: Option<Field<String>>,
    #[serde(default)]
    pub social: Vec<Field<String>>,
}

#[derive(Debug, Clone, PartialEq, Serialize, Deserialize, JsonSchema)]
#[serde(deny_unknown_fields)]
pub struct OpeningPeriod {
    pub day: Weekday,
    /// `HH:MM`, 24-hour.
    pub opens: String,
    /// `HH:MM`, 24-hour.
    pub closes: String,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize, JsonSchema)]
#[serde(rename_all = "snake_case")]
pub enum Weekday {
    Monday,
    Tuesday,
    Wednesday,
    Thursday,
    Friday,
    Saturday,
    Sunday,
}

#[derive(Debug, Clone, Default, PartialEq, Serialize, Deserialize, JsonSchema)]
#[serde(deny_unknown_fields)]
pub struct Actions {
    /// The primary action: book, ask for a quote, enquire.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub book: Option<Action>,
}

/// Something the app can do for a customer. Version 0 has no way to say
/// "the app makes the booking": only opening the business's own page or
/// contacting it.
#[derive(Debug, Clone, PartialEq, Serialize, Deserialize, JsonSchema)]
#[serde(deny_unknown_fields)]
pub struct Action {
    pub kind: ActionKind,
    /// An `https` URL for `link`; a `tel:` or `mailto:` URL for `contact`.
    pub value: String,
    pub source: String,
    pub method: Method,
    #[serde(default)]
    pub verified: bool,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize, JsonSchema)]
#[serde(rename_all = "snake_case")]
pub enum ActionKind {
    /// Opens the business's own page in an in-app browser.
    Link,
    /// Calls or emails the business.
    Contact,
    /// An authorised integration. Refused in version 0.
    Live,
}

#[derive(Debug, Clone, PartialEq, Serialize, Deserialize, JsonSchema)]
#[serde(deny_unknown_fields)]
pub struct Source {
    /// The `https` page or file.
    pub url: String,
    /// When it was fetched, RFC 3339 in UTC.
    pub fetched: String,
}

#[derive(Debug, Clone, PartialEq, Serialize, Deserialize, JsonSchema)]
#[serde(deny_unknown_fields)]
pub struct Preview {
    pub status: PreviewStatus,
    pub consent: Consent,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize, JsonSchema)]
#[serde(rename_all = "snake_case")]
pub enum PreviewStatus {
    /// Made without the business; the app labels every screen
    /// "Concept preview, not an official app".
    Concept,
    /// The business has agreed to the content.
    Approved,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize, JsonSchema)]
#[serde(rename_all = "snake_case")]
pub enum Consent {
    None,
    /// Written permission to use the business's branding and content.
    Written,
}

/// Why a profile is not valid. `path` names the field, as in `services[0].price`.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Problem {
    pub path: String,
    pub message: String,
}

impl std::fmt::Display for Problem {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        write!(f, "{}: {}", self.path, self.message)
    }
}

impl Profile {
    /// Parses and validates a profile.
    pub fn from_json(json: &str) -> Result<Profile, Vec<Problem>> {
        let profile: Profile = serde_json::from_str(json).map_err(|e| {
            vec![Problem {
                path: "$".into(),
                message: format!("not a version 0 profile: {e}"),
            }]
        })?;
        profile.validate()?;
        Ok(profile)
    }

    /// Every rule the JSON Schema can't express. Returns all problems at once.
    pub fn validate(&self) -> Result<(), Vec<Problem>> {
        let mut c = Checker {
            sources: &self.sources,
            problems: Vec::new(),
        };

        if self.schema != SCHEMA_ID {
            c.problem("schema", format!("must be {SCHEMA_ID}"));
        }
        if !valid_id(&self.id) {
            c.problem("id", "must be 1 to 64 lowercase letters, digits and dashes");
        }

        c.text("name", &self.name, MAX_SHORT_TEXT);
        if let Some(f) = &self.tagline {
            c.text("tagline", f, MAX_SHORT_TEXT);
        }
        if let Some(f) = &self.description {
            c.text("description", f, MAX_LONG_TEXT);
        }

        for (path, f) in [
            ("branding.primary", &self.branding.primary),
            ("branding.accent", &self.branding.accent),
            ("branding.background", &self.branding.background),
            ("branding.text", &self.branding.text),
        ] {
            if let Some(f) = f {
                c.field(path, f);
                if !valid_colour(&f.value) {
                    c.problem(path, "must be #RRGGBB");
                }
            }
        }
        for (path, f) in [
            ("branding.heading_font", &self.branding.heading_font),
            ("branding.body_font", &self.branding.body_font),
        ] {
            if let Some(f) = f {
                c.field(path, f);
                let len = f.value.family.chars().count();
                if f.value.family.trim().is_empty() || len > 80 {
                    c.problem(&format!("{path}.family"), "must be 1 to 80 characters");
                }
            }
        }
        if let Some(f) = &self.branding.corner_radius {
            c.field("branding.corner_radius", f);
            if f.value > 64 {
                c.problem("branding.corner_radius", "must be 0 to 64");
            }
        }
        if let Some(f) = &self.branding.theme {
            c.text("branding.theme", f, MAX_SHORT_TEXT);
        }
        for (path, f) in [
            ("branding.logo", &self.branding.logo),
            ("branding.hero", &self.branding.hero),
        ] {
            if let Some(f) = f {
                c.field(path, f);
                if !valid_pack_path(&f.value) {
                    c.problem(
                        path,
                        "must be a relative path inside the pack, such as images/logo.png",
                    );
                }
            }
        }

        for (i, s) in self.services.iter().enumerate() {
            let p = format!("services[{i}]");
            c.text(&format!("{p}.name"), &s.name, MAX_SHORT_TEXT);
            if let Some(f) = &s.price {
                c.price(&format!("{p}.price"), f);
            }
            if let Some(f) = &s.duration_minutes {
                c.field(&format!("{p}.duration_minutes"), f);
                if f.value == 0 || f.value > 24 * 60 {
                    c.problem(&format!("{p}.duration_minutes"), "must be 1 to 1440");
                }
            }
            if let Some(f) = &s.notes {
                c.text(&format!("{p}.notes"), f, MAX_LONG_TEXT);
            }
        }

        if self.products.len() > MAX_PRODUCTS {
            c.problem("products", format!("at most {MAX_PRODUCTS} products"));
        }
        for (i, pr) in self.products.iter().enumerate() {
            let p = format!("products[{i}]");
            c.text(&format!("{p}.name"), &pr.name, MAX_SHORT_TEXT);
            if let Some(f) = &pr.price {
                c.price(&format!("{p}.price"), f);
            }
            if pr.images.len() > MAX_PRODUCT_IMAGES {
                c.problem(
                    &format!("{p}.images"),
                    format!("at most {MAX_PRODUCT_IMAGES} photos"),
                );
            }
            for (j, f) in pr.images.iter().enumerate() {
                c.field(&format!("{p}.images[{j}]"), f);
                if !valid_pack_path(&f.value) {
                    c.problem(
                        &format!("{p}.images[{j}]"),
                        "must be a relative path inside the pack",
                    );
                }
            }
            if let Some(f) = &pr.url {
                c.field(&format!("{p}.url"), f);
                if !web_url(&f.value, &["https"]) {
                    c.problem(&format!("{p}.url"), "must be an https URL with a host");
                }
            }
            if let Some(f) = &pr.description {
                c.text(&format!("{p}.description"), f, MAX_LONG_TEXT);
            }
            if let Some(f) = &pr.available {
                c.field(&format!("{p}.available"), f);
            }
            if let Some(f) = &pr.inventory_quantity {
                c.field(&format!("{p}.inventory_quantity"), f);
            }
            if let Some(f) = &pr.product_type {
                c.text(&format!("{p}.product_type"), f, MAX_SHORT_TEXT);
            }
            if pr.tags.len() > MAX_TAGS {
                c.problem(&format!("{p}.tags"), format!("at most {MAX_TAGS} tags"));
            }
            for (j, f) in pr.tags.iter().enumerate() {
                c.text(&format!("{p}.tags[{j}]"), f, MAX_SHORT_TEXT);
            }
            if pr.variants.len() > MAX_VARIANTS {
                c.problem(
                    &format!("{p}.variants"),
                    format!("at most {MAX_VARIANTS} variants"),
                );
            }
            for (j, v) in pr.variants.iter().enumerate() {
                let q = format!("{p}.variants[{j}]");
                c.text(&format!("{q}.name"), &v.name, MAX_SHORT_TEXT);
                if let Some(f) = &v.price {
                    c.price(&format!("{q}.price"), f);
                }
                if let Some(f) = &v.available {
                    c.field(&format!("{q}.available"), f);
                }
                if let Some(f) = &v.inventory_quantity {
                    c.field(&format!("{q}.inventory_quantity"), f);
                }
            }
            if let Some(f) = &pr.updated {
                c.field(&format!("{p}.updated"), f);
                if !valid_utc_timestamp(&f.value) {
                    c.problem(
                        &format!("{p}.updated"),
                        "must be an RFC 3339 UTC time such as 2026-11-28T10:00:00Z",
                    );
                }
            }
        }

        if let Some(f) = &self.contact.phone {
            c.text("contact.phone", f, 40);
        }
        if let Some(f) = &self.contact.email {
            c.text("contact.email", f, 254);
            if !valid_email(&f.value) {
                c.problem("contact.email", "must be an email address");
            }
        }
        if let Some(f) = &self.contact.address {
            c.text("contact.address", f, 300);
        }
        for (i, f) in self.contact.social.iter().enumerate() {
            let p = format!("contact.social[{i}]");
            c.field(&p, f);
            if !web_url(&f.value, &["https"]) {
                c.problem(&p, "must be an https URL with a host");
            }
        }

        for (i, f) in self.hours.iter().enumerate() {
            let p = format!("hours[{i}]");
            c.field(&p, f);
            match (minutes(&f.value.opens), minutes(&f.value.closes)) {
                // closes before opens means it runs past midnight (22:00 to 02:00).
                (Some(1440), Some(_)) => c.problem(&p, "24:00 is only a closing time"),
                (Some(o), Some(cl)) if o != cl => {}
                (Some(_), Some(_)) => c.problem(&p, "must not open and close at the same time"),
                _ => c.problem(&p, "times must be HH:MM"),
            }
        }

        if let Some(a) = &self.actions.book {
            c.source("actions.book", &a.source);
            match a.kind {
                ActionKind::Link if !web_url(&a.value, &["https"]) => {
                    c.problem("actions.book", "a link must be an https URL with a host")
                }
                ActionKind::Contact if !contact_url(&a.value) => {
                    c.problem("actions.book", "a contact must be a tel: or mailto: URL")
                }
                ActionKind::Live => c.problem(
                    "actions.book",
                    "live actions need an authorised integration and are not in version 0",
                ),
                _ => {}
            }
        }

        for (id, s) in &self.sources {
            let p = format!("sources.{id}");
            if !web_url(&s.url, &["https", "http"]) {
                c.problem(&p, "url must be an http or https URL with a host");
            }
            if !valid_utc_timestamp(&s.fetched) {
                c.problem(
                    &p,
                    "fetched must be an RFC 3339 UTC time such as 2026-11-28T10:00:00Z",
                );
            }
        }

        if self.preview.status == PreviewStatus::Approved
            && self.preview.consent != Consent::Written
        {
            c.problem("preview", "an approved preview needs written consent");
        }

        if c.problems.is_empty() {
            Ok(())
        } else {
            Err(c.problems)
        }
    }

    /// Values a person still has to check, by path.
    pub fn unverified(&self) -> Vec<String> {
        let mut out = Vec::new();
        let mut note = |path: String, verified: bool| {
            if !verified {
                out.push(path);
            }
        };
        note("name".into(), self.name.verified);
        if let Some(f) = &self.tagline {
            note("tagline".into(), f.verified);
        }
        if let Some(f) = &self.description {
            note("description".into(), f.verified);
        }
        for (path, f) in [
            ("branding.primary", &self.branding.primary),
            ("branding.accent", &self.branding.accent),
            ("branding.logo", &self.branding.logo),
            ("branding.hero", &self.branding.hero),
            ("branding.background", &self.branding.background),
            ("branding.text", &self.branding.text),
            ("branding.theme", &self.branding.theme),
        ] {
            if let Some(f) = f {
                note(path.into(), f.verified);
            }
        }
        for (path, f) in [
            ("branding.heading_font", &self.branding.heading_font),
            ("branding.body_font", &self.branding.body_font),
        ] {
            if let Some(f) = f {
                note(path.into(), f.verified);
            }
        }
        if let Some(f) = &self.branding.corner_radius {
            note("branding.corner_radius".into(), f.verified);
        }
        for (i, s) in self.services.iter().enumerate() {
            note(format!("services[{i}].name"), s.name.verified);
            if let Some(f) = &s.price {
                note(format!("services[{i}].price"), f.verified);
            }
            if let Some(f) = &s.duration_minutes {
                note(format!("services[{i}].duration_minutes"), f.verified);
            }
            if let Some(f) = &s.notes {
                note(format!("services[{i}].notes"), f.verified);
            }
        }
        for (i, pr) in self.products.iter().enumerate() {
            note(format!("products[{i}].name"), pr.name.verified);
            if let Some(f) = &pr.price {
                note(format!("products[{i}].price"), f.verified);
            }
            for (j, v) in pr.variants.iter().enumerate() {
                if let Some(f) = &v.price {
                    note(format!("products[{i}].variants[{j}].price"), f.verified);
                }
            }
        }
        for (path, f) in [
            ("contact.phone", &self.contact.phone),
            ("contact.email", &self.contact.email),
            ("contact.address", &self.contact.address),
        ] {
            if let Some(f) = f {
                note(path.into(), f.verified);
            }
        }
        for (i, f) in self.contact.social.iter().enumerate() {
            note(format!("contact.social[{i}]"), f.verified);
        }
        for (i, f) in self.hours.iter().enumerate() {
            note(format!("hours[{i}]"), f.verified);
        }
        if let Some(a) = &self.actions.book {
            note("actions.book".into(), a.verified);
        }
        out
    }
}

/// The JSON Schema for a version-0 profile, as committed in `schemas/`.
pub fn json_schema() -> String {
    let schema = schemars::schema_for!(Profile);
    let mut s = serde_json::to_string_pretty(&schema).expect("schema serialises");
    s.push('\n');
    s
}

struct Checker<'a> {
    sources: &'a BTreeMap<String, Source>,
    problems: Vec<Problem>,
}

impl Checker<'_> {
    fn problem(&mut self, path: &str, message: impl Into<String>) {
        self.problems.push(Problem {
            path: path.into(),
            message: message.into(),
        });
    }

    fn source(&mut self, path: &str, id: &str) {
        if !self.sources.contains_key(id) {
            self.problem(path, format!("source {id:?} is not in sources"));
        }
    }

    fn field<T>(&mut self, path: &str, f: &Field<T>) {
        self.source(path, &f.source);
        if let Some(conf) = f.confidence {
            if !(0.0..=1.0).contains(&conf) {
                self.problem(path, "confidence must be between 0 and 1");
            }
        }
    }

    fn text(&mut self, path: &str, f: &Field<String>, max: usize) {
        self.field(path, f);
        let len = f.value.chars().count();
        if f.value.trim().is_empty() {
            self.problem(path, "must not be empty");
        } else if len > max {
            self.problem(path, format!("must be at most {max} characters"));
        }
    }

    fn price(&mut self, path: &str, f: &Field<Price>) {
        self.field(path, f);
        if !valid_amount(&f.value.amount) {
            self.problem(
                &format!("{path}.amount"),
                "must be digits with an optional two decimals",
            );
        }
        if CURRENCIES
            .binary_search(&f.value.currency.as_str())
            .is_err()
        {
            self.problem(
                &format!("{path}.currency"),
                "must be a current ISO 4217 currency code, such as GBP",
            );
        }
    }
}

fn valid_id(id: &str) -> bool {
    (1..=64).contains(&id.len())
        && id
            .bytes()
            .all(|b| b.is_ascii_lowercase() || b.is_ascii_digit() || b == b'-')
}

fn valid_colour(s: &str) -> bool {
    s.len() == 7 && s.starts_with('#') && s[1..].bytes().all(|b| b.is_ascii_hexdigit())
}

fn valid_pack_path(s: &str) -> bool {
    !s.is_empty()
        && !s.starts_with('/')
        && !s.contains('\\')
        && s.split('/')
            .all(|part| !part.is_empty() && part != "." && part != "..")
}

fn valid_amount(s: &str) -> bool {
    let (whole, frac) = match s.split_once('.') {
        Some((w, f)) => (w, Some(f)),
        None => (s, None),
    };
    !whole.is_empty()
        && whole.bytes().all(|b| b.is_ascii_digit())
        && frac.is_none_or(|f| f.len() == 2 && f.bytes().all(|b| b.is_ascii_digit()))
}

fn minutes(hhmm: &str) -> Option<u32> {
    let (h, m) = hhmm.split_once(':')?;
    if h.len() != 2 || m.len() != 2 {
        return None;
    }
    let (h, m): (u32, u32) = (h.parse().ok()?, m.parse().ok()?);
    // 24:00 is allowed as a closing time.
    (h < 24 && m < 60 || h == 24 && m == 0).then_some(h * 60 + m)
}

fn web_url(s: &str, schemes: &[&str]) -> bool {
    match url::Url::parse(s) {
        Ok(u) => {
            schemes.contains(&u.scheme())
                && u.host_str().is_some_and(|h| !h.is_empty())
                && u.username().is_empty()
                && u.password().is_none()
        }
        Err(_) => false,
    }
}

fn contact_url(s: &str) -> bool {
    if let Some(addr) = s.strip_prefix("mailto:") {
        return valid_email(addr.split('?').next().unwrap_or(""));
    }
    if let Some(num) = s.strip_prefix("tel:") {
        // An extension (RFC 3966 ";ext=123") is allowed and not counted.
        let (num, ext) = match num.split_once(";ext=") {
            Some((n, e)) => (n, Some(e)),
            None => (num, None),
        };
        if ext
            .is_some_and(|e| e.is_empty() || e.len() > 6 || !e.bytes().all(|b| b.is_ascii_digit()))
        {
            return false;
        }
        let digits = num.bytes().filter(|b| b.is_ascii_digit()).count();
        return (5..=15).contains(&digits)
            && num
                .bytes()
                .all(|b| b.is_ascii_digit() || b" +-().".contains(&b));
    }
    false
}

/// local@domain.tld, no spaces. Deliverability is a person's check, not ours.
fn valid_email(s: &str) -> bool {
    let Some((local, domain)) = s.split_once('@') else {
        return false;
    };
    !local.is_empty()
        && !s.chars().any(char::is_whitespace)
        && !domain.contains('@')
        && domain
            .split('.')
            .collect::<Vec<_>>()
            .windows(2)
            .next()
            .is_some()
        && domain.split('.').all(|part| {
            !part.is_empty() && part.bytes().all(|b| b.is_ascii_alphanumeric() || b == b'-')
        })
}

/// RFC 3339 in UTC: `YYYY-MM-DDTHH:MM:SS[.fraction]Z`, with a real date and time.
fn valid_utc_timestamp(s: &str) -> bool {
    let Some(rest) = s.strip_suffix('Z') else {
        return false;
    };
    let (main, frac) = match rest.split_once('.') {
        Some((m, f)) => (m, Some(f)),
        None => (rest, None),
    };
    if frac.is_some_and(|f| f.is_empty() || !f.bytes().all(|b| b.is_ascii_digit())) {
        return false;
    }
    let b = main.as_bytes();
    if b.len() != 19
        || b[4] != b'-'
        || b[7] != b'-'
        || b[10] != b'T'
        || b[13] != b':'
        || b[16] != b':'
    {
        return false;
    }
    let num = |r: std::ops::Range<usize>| -> Option<u32> {
        let part = &main[r];
        part.bytes()
            .all(|b| b.is_ascii_digit())
            .then(|| part.parse().ok())?
    };
    let (Some(y), Some(mo), Some(d), Some(h), Some(mi), Some(sec)) = (
        num(0..4),
        num(5..7),
        num(8..10),
        num(11..13),
        num(14..16),
        num(17..19),
    ) else {
        return false;
    };
    let leap = (y % 4 == 0 && y % 100 != 0) || y % 400 == 0;
    let days = match mo {
        1 | 3 | 5 | 7 | 8 | 10 | 12 => 31,
        4 | 6 | 9 | 11 => 30,
        2 if leap => 29,
        2 => 28,
        _ => return false,
    };
    (1..=days).contains(&d) && h < 24 && mi < 60 && sec <= 60
}
