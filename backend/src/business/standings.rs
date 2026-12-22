//! Cálculo puro de la clasificación (sin I/O): mejor vuelta por piloto, orden,
//! diferencia con el líder y puntos F1. Al ser una función pura sobre una lista
//! de vueltas, se prueba trivialmente y no depende de cómo se guardaron.

use std::collections::HashMap;

use super::{
    model::{Lap, LeaderboardEntry},
    points::points_for_position,
};

pub fn compute_standings(laps: &[Lap]) -> Vec<LeaderboardEntry> {
    let mut best_by_driver: HashMap<&str, (&Lap, usize)> = HashMap::new();
    for lap in laps {
        best_by_driver
            .entry(lap.driver_id.as_str())
            .and_modify(|(best, count)| {
                *count += 1;
                if is_better(lap, best) {
                    *best = lap;
                }
            })
            .or_insert((lap, 1));
    }

    let mut ranked: Vec<(&Lap, usize)> = best_by_driver.into_values().collect();
    // Desempate determinista: tiempo, luego quién lo marcó antes, luego id de piloto.
    ranked.sort_by(|(a, _), (b, _)| {
        a.lap_ms
            .cmp(&b.lap_ms)
            .then(a.recorded_at.cmp(&b.recorded_at))
            .then(a.driver_id.cmp(&b.driver_id))
    });

    let leader_ms = ranked.first().map(|(lap, _)| lap.lap_ms).unwrap_or(0);
    ranked
        .into_iter()
        .enumerate()
        .map(|(index, (lap, laps_count))| {
            let position = index + 1;
            LeaderboardEntry {
                position,
                driver_id: lap.driver_id.clone(),
                driver_name: lap.driver_name.clone(),
                best_lap_ms: lap.lap_ms,
                best_lap_id: lap.id,
                points: points_for_position(position),
                gap_ms: lap.lap_ms - leader_ms,
                laps_count,
            }
        })
        .collect()
}

fn is_better(candidate: &Lap, current: &Lap) -> bool {
    (candidate.lap_ms, candidate.recorded_at) < (current.lap_ms, current.recorded_at)
}
