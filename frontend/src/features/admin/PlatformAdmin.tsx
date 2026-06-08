import { Icon } from "@/components/Icon";
import { Card } from "@/components/UI";

// Stub honnête : la vraie page admin plateforme (vue cross-org, métriques,
// modération) demande des endpoints dédiés côté iam-service qui n'existent
// pas encore. Plutôt qu'afficher des chiffres inventés (247 organisations,
// 1832 utilisateurs, etc.), on assume l'état actuel et on liste ce qui
// arrivera. Visible uniquement par les utilisateurs `is_platform_admin`.

export function PlatformAdmin() {
  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">Admin plateforme</h1>
          <div className="page-subtitle">
            Vue super-admin transverse (cross-organisations)
          </div>
        </div>
      </div>

      <Card>
        <div style={{ padding: 28, textAlign: "center" }}>
          <Icon name="admin" size={28} className="faint" />
          <div style={{ fontSize: 14, fontWeight: 500, marginTop: 12 }}>
            Page non livrée
          </div>
          <div
            className="faint"
            style={{ fontSize: 12, marginTop: 6, maxWidth: 540, marginLeft: "auto", marginRight: "auto", lineHeight: 1.55 }}
          >
            Les endpoints transverses (liste de toutes les organisations,
            tous les utilisateurs, métriques d'usage, modération) ne sont
            pas encore implémentés côté iam-service. Plutôt que d'afficher
            des chiffres mockés, on préfère laisser la page vide jusqu'à la
            sortie des API correspondantes.
          </div>
          <div className="faint mono" style={{ fontSize: 11, marginTop: 14, opacity: 0.6 }}>
            À venir côté backend : <code>GET /internal/platform/orgs</code>,
            <code> /platform/users</code>, <code> /platform/metrics</code>.
          </div>
        </div>
      </Card>
    </div>
  );
}
