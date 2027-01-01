import { useEffect, useRef, useState } from "react";
import type { ProjectApi } from "./api";
import type { Place, TextDocument } from "./documents";
import { t } from "./i18n";

const STEP = 200; // pixels between the sizes asked to the server, which then serves them again

interface Props {
  api: ProjectApi;
  document: TextDocument;
  /** 1 fills the width. */
  zoom: number;
  /** Place to show. `id` grows each time. */
  mark: { place: Place; id: number } | null;
  /** Double click on a page, in points from its top left corner. */
  onPick: (page: number, x: number, y: number) => void;
}

/** Pages of the PDF, as pictures: the former ones stay until the new ones are there. */
export function DocumentPages({ api, document, zoom, mark, onPick }: Props) {
  const box = useRef<HTMLDivElement>(null);
  const target = useRef<HTMLSpanElement>(null);
  const [width, setWidth] = useState(0);

  useEffect(() => {
    const observer = new ResizeObserver(([entry]) => setWidth(entry!.contentRect.width));
    observer.observe(box.current!);
    return () => observer.disconnect();
  }, []);
  useEffect(() => target.current?.scrollIntoView({ block: "center", behavior: "smooth" }), [mark]);

  const { pages, pdf_at: version } = document.compiled!;
  const pixels = Math.min(3600, Math.ceil((width * zoom * window.devicePixelRatio) / STEP) * STEP);
  return (
    <div className="pages" ref={box}>
      {width > 0 &&
        pages.map(([across, down], index) => (
          <figure
            key={index}
            className="page"
            style={{ width: width * zoom, aspectRatio: `${across} / ${down}` }}
            onDoubleClick={(e) => {
              const { left, top, width: shown } = e.currentTarget.getBoundingClientRect();
              const scale = across / shown;
              onPick(index + 1, (e.clientX - left) * scale, (e.clientY - top) * scale);
            }}
          >
            <img
              src={api.pageUrl(document.name, index + 1, pixels, version)}
              alt={t("Page {n}", { n: index + 1 })}
              loading="lazy"
              draggable={false}
            />
            {mark?.place.page === index + 1 && (
              <span
                key={mark.id}
                ref={target}
                className="page-mark"
                style={{
                  left: `${(100 * mark.place.x) / across}%`,
                  top: `${(100 * mark.place.y) / down}%`,
                  width: `${(100 * mark.place.width) / across}%`,
                  height: `${(100 * mark.place.height) / down}%`,
                }}
              />
            )}
          </figure>
        ))}
    </div>
  );
}
