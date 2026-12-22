import 'package:flutter/material.dart';
import 'package:model_viewer_plus/model_viewer_plus.dart';

/// Visor 3D del monoplaza generado con Blender (`blender/generate_f1_car.py`).
/// El GLB trae una animación de ruedas: se reproduce solo mientras la vuelta corre.
class CarViewer extends StatelessWidget {
  const CarViewer({super.key, required this.isRunning});
  final bool isRunning;

  @override
  Widget build(BuildContext context) {
    return ModelViewer(
      // La key fuerza a recrear el visor al cambiar de estado (sus props no son reactivas).
      key: ValueKey(isRunning),
      src: 'assets/models/f1_car.glb',
      alt: 'Monoplaza Formula Uno',
      autoRotate: true,
      rotationPerSecond: isRunning ? '120deg' : '20deg',
      autoPlay: isRunning,
      cameraControls: true,
      disableZoom: true,
      backgroundColor: const Color(0xFF15171C),
    );
  }
}
