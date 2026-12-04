// Aliases over the generated schema. Do not hand-write message shapes here.
import type { components } from "./schema";

type Schemas = components["schemas"];

export type Snapshot = Schemas["Snapshot"];
export type Tick = Schemas["Tick"];
export type Ack = Schemas["Ack"];
export type Health = Schemas["Health"];
export type Perf = Schemas["Perf"];
export type Hospital = Schemas["HospitalView"];
export type Ambulance = Schemas["AmbulanceView"];
export type FloodPoint = Schemas["FloodPointView"];
export type EventItem = Schemas["EventView"];
export type Impact = Schemas["Impact"];
export type Scenario = Schemas["ScenarioView"];
export type SimStatus = Schemas["SimStatus"];
export type Recommendation = Schemas["Recommendation"];
export type Report = Schemas["ReportView"];
export type Candidate = Schemas["Candidate"];
export type SampleReport = Schemas["SampleReport"];
export type Drafts = Schemas["Drafts"];
export type Weather = Schemas["WeatherView"];
export type Preset = Schemas["WhatIfRequest"]["preset"];
export type FloodRoads = Schemas["FloodRoads"];
export type ErView = Schemas["ErView"];
export type Speed = SimStatus["speed"];

export type ServerMessage =
  | Schemas["SnapshotMessage"]
  | Schemas["TickMessage"]
  | Schemas["EventMessage"]
  | Schemas["RecommendationMessage"]
  | Schemas["AckMessage"]
  | Schemas["ReportMessage"]
  | Schemas["DraftsMessage"]
  | Schemas["WeatherMessage"];
