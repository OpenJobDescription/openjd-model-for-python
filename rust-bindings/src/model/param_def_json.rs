// Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
// SPDX-License-Identifier: Apache-2.0

//! Write a decoded parameter definition back to its template form, for
//! pickle.
//!
//! openjd-model's `JobParameterDefinition` and
//! `EnvironmentParameterDefinition` deserialize from the template form but
//! do not serialize. These functions write the JSON that deserializes to an
//! equal definition: every field that is set, under its template name, with
//! a number that was written as a string (a `FLOAT` default of `"1.50"`)
//! written as that string, so the spelling survives the round trip.

use openjd_model::template::{
    EnvironmentParameterDefinition, EnvironmentParameterValue, FileFilter, FlexFloat, FlexInt,
    JobParameterDefinition,
};
use openjd_model::types::{DataFlow, ObjectType};
use serde_json::{json, Map, Value};

struct Obj(Map<String, Value>);

impl Obj {
    fn new() -> Self {
        Self(Map::new())
    }
    fn put(&mut self, key: &str, value: Option<Value>) -> &mut Self {
        if let Some(v) = value {
            self.0.insert(key.to_string(), v);
        }
        self
    }
    fn done(&mut self) -> Value {
        Value::Object(std::mem::take(&mut self.0))
    }
}

fn int(v: &FlexInt) -> Value {
    json!(v.0)
}

fn float(v: &FlexFloat) -> Value {
    match &v.1 {
        Some(text) => json!(text),
        None => json!(v.0),
    }
}

fn opt<T>(v: &Option<T>, f: impl Fn(&T) -> Value) -> Option<Value> {
    v.as_ref().map(f)
}

fn list<T>(v: &Option<Vec<T>>, f: impl Fn(&T) -> Value) -> Option<Value> {
    v.as_ref()
        .map(|items| Value::Array(items.iter().map(f).collect()))
}

fn strings(v: &Option<Vec<String>>) -> Option<Value> {
    list(v, |s| json!(s))
}

fn usize_(v: &Option<usize>) -> Option<Value> {
    v.map(|n| json!(n))
}

fn text(v: &Option<String>) -> Option<Value> {
    v.as_ref().map(|s| json!(s))
}

fn object_type(t: &ObjectType) -> Value {
    json!(match t {
        ObjectType::File => "FILE",
        ObjectType::Directory => "DIRECTORY",
    })
}

fn data_flow(d: &DataFlow) -> Value {
    json!(match d {
        DataFlow::None => "NONE",
        DataFlow::In => "IN",
        DataFlow::Out => "OUT",
        DataFlow::Inout => "INOUT",
    })
}

fn file_filter(f: &FileFilter) -> Value {
    json!({"label": f.label, "patterns": f.patterns})
}

/// The fields every `userInterface` has, plus the type's own.
fn ui(
    control: &Option<String>,
    label: &Option<String>,
    group_label: &Option<String>,
    extra: &[(&str, Option<Value>)],
) -> Value {
    let mut o = Obj::new();
    o.put("control", text(control))
        .put("label", text(label))
        .put("groupLabel", text(group_label));
    for (k, v) in extra {
        o.put(k, v.clone());
    }
    o.done()
}

macro_rules! simple_ui {
    ($u:expr) => {
        opt($u, |u| ui(&u.control, &u.label, &u.group_label, &[]))
    };
}

// openjd-model does not export the item-constraint and `BoolValue`
// types, so these read their fields through macros rather than functions
// that would have to name them.
macro_rules! boolean {
    () => {
        |v| json!(v.0)
    };
}

macro_rules! string_items {
    () => {
        |c| {
            Obj::new()
                .put("allowedValues", strings(&c.allowed_values))
                .put("minLength", usize_(&c.min_length))
                .put("maxLength", usize_(&c.max_length))
                .done()
        }
    };
}

macro_rules! int_items {
    () => {
        |c| {
            Obj::new()
                .put("allowedValues", list(&c.allowed_values, int))
                .put("minValue", opt(&c.min_value, int))
                .put("maxValue", opt(&c.max_value, int))
                .done()
        }
    };
}

/// The template form of `def`, which deserializes to an equal definition.
pub(crate) fn job_param_def_to_json(def: &JobParameterDefinition) -> Value {
    let mut o = Obj::new();
    o.put("name", Some(json!(def.name())))
        .put("type", Some(json!(def.type_name())));
    match def {
        JobParameterDefinition::STRING(p) => {
            o.put("description", opt(&p.description, |d| json!(d.0)))
                .put("default", text(&p.default))
                .put("allowedValues", strings(&p.allowed_values))
                .put("minLength", usize_(&p.min_length))
                .put("maxLength", usize_(&p.max_length))
                .put("userInterface", simple_ui!(&p.user_interface));
        }
        JobParameterDefinition::INT(p) => {
            o.put("description", opt(&p.description, |d| json!(d.0)))
                .put("default", opt(&p.default, int))
                .put("allowedValues", list(&p.allowed_values.0, int))
                .put("minValue", opt(&p.min_value, int))
                .put("maxValue", opt(&p.max_value, int))
                .put(
                    "userInterface",
                    opt(&p.user_interface, |u| {
                        ui(
                            &u.control,
                            &u.label,
                            &u.group_label,
                            &[("singleStepDelta", opt(&u.single_step_delta, int))],
                        )
                    }),
                );
        }
        JobParameterDefinition::FLOAT(p) => {
            o.put("description", opt(&p.description, |d| json!(d.0)))
                .put("default", opt(&p.default, float))
                .put("allowedValues", list(&p.allowed_values.0, float))
                .put("minValue", opt(&p.min_value, float))
                .put("maxValue", opt(&p.max_value, float))
                .put(
                    "userInterface",
                    opt(&p.user_interface, |u| {
                        ui(
                            &u.control,
                            &u.label,
                            &u.group_label,
                            &[
                                ("decimals", opt(&u.decimals, int)),
                                ("singleStepDelta", opt(&u.single_step_delta, float)),
                            ],
                        )
                    }),
                );
        }
        JobParameterDefinition::PATH(p) => {
            o.put("description", opt(&p.description, |d| json!(d.0)))
                .put("default", text(&p.default))
                .put("allowedValues", strings(&p.allowed_values))
                .put("minLength", usize_(&p.min_length))
                .put("maxLength", usize_(&p.max_length))
                .put("objectType", opt(&p.object_type, object_type))
                .put("dataFlow", opt(&p.data_flow, data_flow))
                .put(
                    "userInterface",
                    opt(&p.user_interface, |u| {
                        ui(
                            &u.control,
                            &u.label,
                            &u.group_label,
                            &[
                                ("fileFilters", list(&u.file_filters, file_filter)),
                                (
                                    "fileFilterDefault",
                                    opt(&u.file_filter_default, file_filter),
                                ),
                            ],
                        )
                    }),
                );
        }
        JobParameterDefinition::BOOL(p) => {
            o.put("description", opt(&p.description, |d| json!(d.0)))
                .put("default", opt(&p.default, boolean!()))
                .put("userInterface", simple_ui!(&p.user_interface));
        }
        JobParameterDefinition::RANGE_EXPR(p) => {
            o.put("description", opt(&p.description, |d| json!(d.0)))
                .put("default", text(&p.default))
                .put("minLength", usize_(&p.min_length))
                .put("maxLength", usize_(&p.max_length))
                .put("userInterface", simple_ui!(&p.user_interface));
        }
        JobParameterDefinition::LIST_STRING(p) => {
            o.put("description", opt(&p.description, |d| json!(d.0)))
                .put("default", strings(&p.default))
                .put("minLength", usize_(&p.min_length))
                .put("maxLength", usize_(&p.max_length))
                .put("item", opt(&p.item, string_items!()))
                .put("userInterface", simple_ui!(&p.user_interface));
        }
        JobParameterDefinition::LIST_PATH(p) => {
            o.put("description", opt(&p.description, |d| json!(d.0)))
                .put("objectType", opt(&p.object_type, object_type))
                .put("dataFlow", opt(&p.data_flow, data_flow))
                .put("default", strings(&p.default))
                .put("minLength", usize_(&p.min_length))
                .put("maxLength", usize_(&p.max_length))
                .put("item", opt(&p.item, string_items!()))
                .put(
                    "userInterface",
                    opt(&p.user_interface, |u| {
                        ui(
                            &u.control,
                            &u.label,
                            &u.group_label,
                            &[
                                ("fileFilters", list(&u.file_filters, file_filter)),
                                (
                                    "fileFilterDefault",
                                    opt(&u.file_filter_default, file_filter),
                                ),
                            ],
                        )
                    }),
                );
        }
        JobParameterDefinition::LIST_INT(p) => {
            o.put("description", opt(&p.description, |d| json!(d.0)))
                .put("default", list(&p.default, int))
                .put("minLength", usize_(&p.min_length))
                .put("maxLength", usize_(&p.max_length))
                .put("item", opt(&p.item, int_items!()))
                .put(
                    "userInterface",
                    opt(&p.user_interface, |u| {
                        ui(
                            &u.control,
                            &u.label,
                            &u.group_label,
                            &[("singleStepDelta", opt(&u.single_step_delta, int))],
                        )
                    }),
                );
        }
        JobParameterDefinition::LIST_FLOAT(p) => {
            o.put("description", opt(&p.description, |d| json!(d.0)))
                .put("default", list(&p.default, float))
                .put("minLength", usize_(&p.min_length))
                .put("maxLength", usize_(&p.max_length))
                .put(
                    "item",
                    opt(&p.item, |c| {
                        Obj::new()
                            .put("allowedValues", list(&c.allowed_values, float))
                            .put("minValue", opt(&c.min_value, float))
                            .put("maxValue", opt(&c.max_value, float))
                            .done()
                    }),
                )
                .put(
                    "userInterface",
                    opt(&p.user_interface, |u| {
                        ui(
                            &u.control,
                            &u.label,
                            &u.group_label,
                            &[
                                ("decimals", opt(&u.decimals, int)),
                                ("singleStepDelta", opt(&u.single_step_delta, float)),
                            ],
                        )
                    }),
                );
        }
        JobParameterDefinition::LIST_BOOL(p) => {
            o.put("description", opt(&p.description, |d| json!(d.0)))
                .put("default", list(&p.default, boolean!()))
                .put("minLength", usize_(&p.min_length))
                .put("maxLength", usize_(&p.max_length))
                .put("userInterface", simple_ui!(&p.user_interface));
        }
        JobParameterDefinition::LIST_LIST_INT(p) => {
            o.put("description", opt(&p.description, |d| json!(d.0)))
                .put(
                    "default",
                    list(&p.default, |row| {
                        Value::Array(row.iter().map(int).collect())
                    }),
                )
                .put("minLength", usize_(&p.min_length))
                .put("maxLength", usize_(&p.max_length))
                .put(
                    "item",
                    opt(&p.item, |c| {
                        Obj::new()
                            .put("minLength", usize_(&c.min_length))
                            .put("maxLength", usize_(&c.max_length))
                            .put("item", opt(&c.item, int_items!()))
                            .done()
                    }),
                )
                .put("userInterface", simple_ui!(&p.user_interface));
        }
    }
    o.done()
}

/// The template form of an `ENV_PARAMS` definition: its job-parameter
/// shape, with the `default` as written.
pub(crate) fn env_param_def_to_json(def: &EnvironmentParameterDefinition) -> Value {
    let mut value = job_param_def_to_json(&def.definition);
    if let (Some(default), Value::Object(obj)) = (&def.default, &mut value) {
        let d = match default {
            EnvironmentParameterValue::FormatString(fs) => json!(fs.raw()),
            EnvironmentParameterValue::Literal(v) => v.clone(),
            // Not `#[non_exhaustive]` today; the arm keeps the binding
            // compiling if it becomes so.
            #[allow(unreachable_patterns)]
            _ => return value,
        };
        obj.insert("default".to_string(), d);
    }
    value
}
