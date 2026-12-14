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
    'Apply filters': ('Aplicar filtros', 'Appliquer les filtres'), 'Clear filters': ('Limpiar filtros', 'Effacer les filtres'),
    'Observation map': ('Mapa de observaciones', 'Carte des observations'),
    'Circles show measurements in 2° grid cells. Larger circles indicate more measurements.':
        ('Los círculos agrupan mediciones en celdas de 2°. El tamaño indica cuántas hay.', 'Les cercles regroupent les mesures dans des mailles de 2°. Leur taille indique le nombre de mesures.'),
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
