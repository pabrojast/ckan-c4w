import { annualPoints, indexArea } from "./annual-area";
import type { AnnualSource, AreaRequest, AreaReply, AnnualPoint } from "./annual-area";
import { getJson } from "./load";
import type { Sites, ObservationSeries } from "./types";

const indices = new Map<string, Promise<ReturnType<typeof indexArea>>>();
const sites = new Map<string, Promise<Sites>>();
let latest = 0;

function cached<T>(cache: Map<string, Promise<T>>, url: string, load: () => Promise<T>): Promise<T> {
  let data = cache.get(url);
  if (!data) {
    data = load().catch(err => { cache.delete(url); throw err; });
    cache.set(url, data);
  }
  return data;
}

function loadIndex(source: AnnualSource) {
  return cached(indices, source.seriesUrl, async () => {
    const [locations, series] = await Promise.all([
      cached(sites, source.sitesUrl, () => getJson<Sites>(source.sitesUrl)),
      getJson<ObservationSeries>(source.seriesUrl),
    ]);
    return indexArea(source, locations, series);
  });
}

self.onmessage = async ({data}: MessageEvent<AreaRequest>) => {
  const {id, sources, cells} = data;
  latest = id;
  const points: Record<string, AnnualPoint[]> = {};
  try {
    // Loading one public series at a time limits peak memory on mobile.
    for (const source of sources) {
      const index = await loadIndex(source);
      if (id !== latest) return;
      points[source.seriesUrl] = annualPoints(index, cells);
    }
    self.postMessage({id, points} satisfies AreaReply);
  } catch {
    if (id === latest) self.postMessage({id} satisfies AreaReply);
  }
};
