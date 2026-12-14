"""Explorer interface copy for the three languages of the dataset dashboards."""
LABELS = {
    'Global data explorer': ('Explorador mundial de datos', 'Explorateur mondial de données'),
    'Explore water observations by country, parameter and year.': ('Explora las observaciones del agua por país, parámetro y año.', 'Explorez les observations sur l’eau par pays, paramètre et année.'),
    'Datasets': ('Datasets', 'Jeux de données'), 'Measurements': ('Mediciones', 'Mesures'),
    'Observation period': ('Período observado', 'Période observée'), 'Country': ('País', 'Pays'),
    'Parameter': ('Parámetro', 'Paramètre'), 'From year': ('Desde el año', 'Année de début'),
    'To year': ('Hasta el año', 'Année de fin'), 'All countries': ('Todos los países', 'Tous les pays'),
    'All parameters': ('Todos los parámetros', 'Tous les paramètres'), 'Search': ('Buscar', 'Rechercher'),
    'Dataset, source or parameter': ('Dataset, fuente o parámetro', 'Jeu de données, source ou paramètre'),
    'Show datasets': ('Ver datasets', 'Afficher les jeux de données'),
    'View dataset list': ('Ver lista de datasets', 'Voir la liste des jeux de données'),
    'Edit filters': ('Editar filtros', 'Modifier les filtres'),
    'Close details': ('Cerrar ficha', 'Fermer la fiche'),
    'Center of 2° cell': ('Centro de celda de 2°', 'Centre de la maille de 2°'),
    'Datasets in this area': ('Datasets en esta zona', 'Jeux de données dans cette zone'),
    'Parameter cleared because it is unavailable in this country.':
        ('Se quitó el parámetro porque no está disponible en este país.', 'Le paramètre a été retiré car il est indisponible dans ce pays.'),
    'Clear filters': ('Limpiar filtros', 'Effacer les filtres'),
    'Observation map': ('Mapa de observaciones', 'Carte des observations'),
    'Filters': ('Filtros', 'Filtres'),
    'Zoom or move the map to filter the dataset list. Select a circle for details.':
        ('Acerca o mueve el mapa para filtrar la lista de datasets. Selecciona un círculo para ver el detalle.',
         'Zoomez ou déplacez la carte pour filtrer la liste des jeux de données. Sélectionnez un cercle pour voir le détail.'),
    'Zoom or move the map to filter the datasets and the annual comparison. Select a circle for details.':
        ('Acerca o mueve el mapa para filtrar los datasets y la comparación anual. Selecciona un círculo para ver el detalle.',
         'Zoomez ou déplacez la carte pour filtrer les jeux de données et la comparaison annuelle. Sélectionnez un cercle pour voir le détail.'),
    'Measurements per 2° cell': ('Mediciones por celda de 2°', 'Mesures par maille de 2°'),
    'Larger circles indicate more measurements.': ('Los círculos más grandes indican más mediciones.', 'Les grands cercles indiquent davantage de mesures.'),
    'Fewer': ('Menos', 'Moins'), 'More': ('Más', 'Plus'),
    'Sort by': ('Ordenar por', 'Trier par'),
    'Most measurements': ('Más mediciones', 'Nombre de mesures décroissant'),
    'Dataset name (A–Z)': ('Nombre del dataset (A–Z)', 'Nom du jeu de données (A–Z)'),
    'Apply order': ('Aplicar orden', 'Appliquer le tri'),
    'Datasets in the visible area': ('Datasets en el área visible', 'Jeux de données dans la zone visible'),
    'Measurements in the visible area': ('Mediciones en el área visible', 'Mesures dans la zone visible'),
    'Total measurements': ('Mediciones totales', 'Nombre total de mesures'),
    'Show all filtered datasets': ('Ver todos los resultados', 'Voir tous les résultats'),
    'No datasets have mapped measurements here. Zoom out or move the map to another area.':
        ('Ningún dataset tiene mediciones en esta zona del mapa. Aleja el zoom o desplázate a otra zona.',
         'Aucun jeu de données ne contient de mesures cartographiées ici. Dézoomez ou déplacez la carte vers une autre zone.'),
    'Datasets without mapped measurements': ('Datasets sin mediciones en el mapa', 'Jeux de données sans mesures cartographiées'),
    'Dataset results': ('Datasets encontrados', 'Résultats par jeu de données'),
    'No datasets match these filters.': ('Ningún dataset coincide con estos filtros.', 'Aucun jeu de données ne correspond à ces filtres.'),
    'Remove a filter or widen the year range.': ('Quita un filtro o amplía el período.', 'Retirez un filtre ou élargissez la période.'),
    'No mapped measurements for this selection.': ('Esta selección carece de mediciones con coordenadas.', 'Aucune mesure géolocalisée pour cette sélection.'),
    'No public coordinates in this selection': ('Sin coordenadas públicas en esta selección', 'Aucune coordonnée publique dans cette sélection'),
    'Open dashboard': ('Abrir dashboard', 'Ouvrir le tableau de bord'), 'Download data': ('Descargar datos', 'Télécharger les données'),
    'View files': ('Ver archivos', 'Voir les fichiers'), 'Parameters': ('Parámetros', 'Paramètres'),
    'Declared coverage': ('Cobertura declarada', 'Couverture déclarée'), 'Years with data': ('Años con datos', 'Années avec données'),
    'Annual comparison': ('Comparación anual', 'Comparaison annuelle'), 'Year': ('Año', 'Année'),
    'How the comparison is calculated': ('Cómo se calcula la comparación', 'Comment la comparaison est calculée'),
    'Annual comparison in the visible area': ('Comparación anual del área visible', 'Comparaison annuelle dans la zone visible'),
    'Show on chart': ('Mostrar en el gráfico', 'Afficher sur le graphique'),
    'Measurements per year': ('Mediciones por año', 'Mesures par an'),
    'Download annual table (CSV)': ('Descargar tabla anual (CSV)', 'Télécharger le tableau annuel (CSV)'),
    'Calculating the annual comparison for this area…': ('Calculando la comparación anual de esta zona…', 'Calcul de la comparaison annuelle dans cette zone…'),
    'No annual observations in the visible area.': ('No hay observaciones anuales en el área visible.', 'Aucune observation annuelle dans la zone visible.'),
    'The annual comparison for this area could not be loaded.': ('No se pudo cargar la comparación anual de esta zona.', 'Impossible de charger la comparaison annuelle pour cette zone.'),
    'Try again': ('Reintentar', 'Réessayer'),
    'Annual median': ('Mediana anual', 'Médiane annuelle'), 'Source': ('Fuente', 'Source'),
    'Annual medians of published site-period values. Each value has equal weight. Lines are grouped by the time resolution of the source.':
        ('Medianas anuales de los valores publicados por sitio y período, con igual peso por valor. Las líneas se agrupan por resolución temporal de la fuente.',
         'Médianes annuelles des valeurs publiées par site et période, à poids égal. Les courbes sont regroupées par résolution temporelle de la source.'),
    'Select a parameter to compare annual observations.': ('Elige un parámetro para comparar las observaciones anuales.', 'Sélectionnez un paramètre pour comparer les observations annuelles.'),
    'View annual values': ('Ver valores anuales', 'Voir les valeurs annuelles'), 'Reported ranges or limits': ('Rangos o límites reportados', 'Intervalles ou limites déclarés'),
    'Daily': ('Diaria', 'Journalière'), 'Monthly': ('Mensual', 'Mensuelle'), 'Yearly': ('Anual', 'Annuelle'),
    'Share view': ('Compartir vista', 'Partager la vue'), 'Link copied': ('Enlace copiado', 'Lien copié'),
    'Enter years from 1 to 9999, with the start before or equal to the end.':
        ('Introduce años entre 1 y 9999, en orden cronológico.', 'Saisissez des années entre 1 et 9999, dans l’ordre chronologique.'),
    'This dataset has no indexed measurements yet.': ('Este dataset aún no tiene mediciones indexadas.', 'Les mesures de ce jeu de données ne sont pas encore indexées.'),
    'Map unavailable. The dataset list is below.': ('Mapa no disponible. La lista se encuentra debajo.', 'Carte indisponible. La liste figure ci-dessous.'),
    'Remove': ('Quitar', 'Retirer'), 'Available datasets': ('Datasets disponibles', 'Jeux de données disponibles'),
}


def translator(lang):
    def translate(label):
        pair = LABELS.get(label)
        return pair[0 if lang == 'es' else 1] if pair and lang in ('es', 'fr') else label
    return translate
