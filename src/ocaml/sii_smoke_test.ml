open Sii_numeric
open Sii_types

let string_of_warning_level = function
  | Nominal -> "Nominal"
  | Watch -> "Watch"
  | High -> "High"
  | Critical -> "Critical"

let () =
  let weights = {
    w_strain = 0.20;
    w_strain_velocity = 0.15;
    w_rupture_tendency = 0.20;
    w_topology_loss = 0.15;
    w_propagation_risk = 0.10;
    w_memory_burden = 0.10;
    w_persistence_tendency = 0.10;
  } in

  let inputs = {
    strain = 0.80;
    strain_velocity = 0.70;
    rupture_tendency = 0.90;
    topology_loss = 1.00;
    propagation_risk = 0.60;
    memory_burden = 0.50;
    persistence_tendency = 0.40;
  } in

  let thresholds = {
    tau_watch = 0.30;
    tau_high = 0.60;
    tau_critical = 0.85;
  } in

  let module E = Sii_basic_float_engine.BasicFloatEngine in
  let score = E.compute_sii weights inputs in
  let level = E.classify_sii thresholds weights inputs in
  let dist = E.distance_to_nearest_threshold thresholds weights inputs in

  Printf.printf "engine=%s\n" E.engine_name;
  Printf.printf "precision=%s\n" E.precision_guarantee;
  Printf.printf "score=%.6f\n" score;
  Printf.printf "level=%s\n" (string_of_warning_level level);
  Printf.printf "distance_to_nearest_threshold=%.6f\n" dist
