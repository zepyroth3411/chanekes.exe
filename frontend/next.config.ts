
import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  async rewrites() {
    return [
      // Consultar segmentos viales
      {
        source: "/api/roads",
        destination: "http://127.0.0.1:8000/roads",
      },

      // Actualizar estado de un segmento
      {
        source: "/api/roads/:segmentId/status",
        destination:
          "http://127.0.0.1:8000/roads/:segmentId/status",
      },

      // Consultar estado de NEXUS Core
      {
        source: "/api/health",
        destination: "http://127.0.0.1:8000/health",
      },

      {
  source: "/api/roads/viewport",
  destination: "http://127.0.0.1:8000/roads/viewport",
},
    ];
  },
};

export default nextConfig;
