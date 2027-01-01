import { t, type TextKey } from "./i18n";

/** Drawn objects of the library, by family. Their pictures come from scripts/object_icons.py. */
export const FAMILIES: { title: TextKey; objects: Record<string, TextKey> }[] = [
  {
    title: "Computers",
    objects: {
      server: "Server",
      rack: "Rack",
      "data centre": "Data centre",
      computer: "Computer",
      laptop: "Laptop",
      phone: "Phone",
      cpu: "Processor",
      gpu: "Graphics card",
      memory: "Memory",
      cache: "Cache",
      storage: "Storage",
      drive: "Disk",
    },
  },
  {
    title: "Network",
    objects: {
      cloud: "Cloud",
      globe: "Internet",
      router: "Router",
      switch: "Switch",
      antenna: "Antenna",
      balancer: "Load balancer",
      queue: "Queue",
      message: "Message",
    },
  },
  {
    title: "Work and methods",
    objects: {
      scheduler: "Scheduler",
      clock: "Clock",
      gears: "Processing",
      "neural network": "Neural network",
      forecast: "Prediction",
      chart: "Chart",
      gauge: "Gauge",
      funnel: "Filter",
      magnifier: "Search",
      flask: "Experiment",
      bulb: "Idea",
    },
  },
  {
    title: "Data and software",
    objects: {
      document: "Document",
      documents: "Documents",
      folder: "Folder",
      table: "Table",
      code: "Code",
      container: "Container",
      containers: "Containers",
      picture: "Picture",
    },
  },
  {
    title: "Energy and sensors",
    objects: {
      energy: "Energy",
      battery: "Battery",
      plug: "Mains plug",
      thermometer: "Temperature",
      fan: "Fan",
      sensor: "Sensor",
      camera: "Camera",
    },
  },
  {
    title: "People and signs",
    objects: { person: "Person", people: "People", robot: "Robot", lock: "Lock", warning: "Warning" },
  },
];

const NAMES: Record<string, TextKey> = Object.assign({}, ...FAMILIES.map((f) => f.objects));
const PICTURES = import.meta.glob<string>("./objects/*.svg", { eager: true, query: "?url", import: "default" });

/** Address of the picture of an object, or undefined for one that the source draws itself. */
export const pictureOf = (name: string): string | undefined => PICTURES[`./objects/${name.replaceAll(" ", "-")}.svg`];
export const objectName = (name: string) => (NAMES[name] ? t(NAMES[name]) : name);
export const isObject = (name: string) => name in NAMES;
