//! Sistema de puntos estilo F1. Es una regla del juego, así que vive en negocio:
//! ni el handler HTTP ni la consulta SQL deciden cuántos puntos vale un puesto.

/// Puntos para las posiciones 1..=10. Del 11.º en adelante: 0.
pub const F1_POINTS: [u32; 10] = [25, 18, 15, 12, 10, 8, 6, 4, 2, 1];

/// `position` empieza en 1 (posición 0 no existe y devuelve 0 puntos).
pub fn points_for_position(position: usize) -> u32 {
    position
        .checked_sub(1)
        .and_then(|index| F1_POINTS.get(index))
        .copied()
        .unwrap_or(0)
}
