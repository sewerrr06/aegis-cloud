"use client";
import { useEffect, useState } from "react";
import {
  ReactFlow,
  Controls,
  Background,
  Position,
  MiniMap,
  MarkerType,
  Node,
  Edge,
} from "@xyflow/react";
import {
  Database,
  Boxes,
  Network,
  Layers,
  Mail,
  Shield,
  Cloud,
  Server,
} from "lucide-react";

export const colors: Record<string, string> = {
  RDS: "#78a9ff",
  ECS: "#ffa35f",
  ALB: "#b79aff",
  SQS: "#ff89b9",
  SG: "#6ecfc7",
  VPC: "#87abd7",
  Subnet: "#87abd7",
  Cluster: "#ffa35f",
  Target: "#b79aff",
};
export const health = ["#53dfad", "#b2bfd3", "#fabe53", "#fb7185"];
export function Badge({ kind }: { kind: string }) {
  const Icon =
    (
      {
        RDS: Database,
        ECS: Boxes,
        ALB: Network,
        SQS: Mail,
        SG: Shield,
        VPC: Cloud,
        Cluster: Server,
      } as any
    )[kind] || Layers;
  return (
    <span
      className="badge"
      style={{ background: colors[kind] + "22", color: colors[kind] }}
    >
      <Icon size={20} />
    </span>
  );
}
export default function MapView({
  graph,
  selected,
  pick,
  impact,
  mode,
  query,
}: any) {
  const [layout, setLayout] = useState<any>();
  useEffect(() => {
    let active = true;
    async function arrange() {
      const ELK = (await import("elkjs/lib/elk.bundled.js")).default;
      const edges = graph.edges.filter(
        (e: any) =>
          mode === "Physical" ||
          ["depends_on", "consumes_from", "produces_to"].includes(e.type),
      );
      let nodes = Object.values(graph.nodes).filter(
        (n: any) =>
          mode === "Physical" ||
          (["ECS", "RDS", "SQS"].includes(n.kind) && !n.name.endsWith("-dlq")),
      );
      if (mode === "Focus") {
        const group = new Set([selected]);
        for (let step = 0; step < nodes.length; step++) {
          for (const e of edges) {
            if (group.has(e.src) || group.has(e.dst)) {
              group.add(e.src);
              group.add(e.dst);
            }
          }
        }
        nodes = nodes.filter((n: any) => group.has(n.name));
      }
      const names = new Set(nodes.map((n: any) => n.name));
      const links = edges.filter(
        (e: any) => names.has(e.src) && names.has(e.dst),
      );
      const result = await new ELK().layout({
        id: "root",
        layoutOptions: {
          "elk.algorithm": "layered",
          "elk.direction": "RIGHT",
          "elk.layered.spacing.nodeNodeBetweenLayers": "68",
          "elk.spacing.nodeNode": "32",
          "elk.separateConnectedComponents": "false",
        },
        children: nodes.map((n: any) => ({
          id: n.name,
          width: 182,
          height: 66,
        })),
        edges: links.map((e: any, i: number) => ({
          id: String(i),
          sources: [e.src],
          targets: [e.dst],
        })),
      });
      if (active) setLayout({ points: result.children, links, graph, mode });
    }
    arrange();
    return () => {
      active = false;
    };
  }, [graph, mode, mode === "Focus" ? selected : ""]);
  if (layout?.graph !== graph || layout?.mode !== mode)
    return <div className="loading">Mapping dependencies…</div>;
  const nodes: Node[] = layout.points.map(({ id, x, y }: any) => {
    const n = graph.nodes[id],
      state = impact[id]?.level || 0;
    return {
      id,
      position: { x, y },
      sourcePosition: Position.Right,
      targetPosition: Position.Left,
      style: {
        opacity: (id + " " + n.kind).toLowerCase().includes(query.toLowerCase())
          ? 1
          : 0.19,
        borderColor: state
          ? health[state]
          : id === selected
            ? "#56d6ff"
            : "#34445e",
        background: state ? "#30212c" : id === selected ? "#112e42" : "#131e30",
        boxShadow: id === selected ? "0 0 0 3px #51ceff36" : "0 4px 10px #0003",
      },
      data: {
        label: (
          <div className="row">
            <Badge kind={n.kind} />
            <div>
              <b>{id}</b>
              <small>{impact[id]?.status || n.kind}</small>
            </div>
            <i style={{ background: health[state] }} />
          </div>
        ),
      },
    };
  });
  const edges: Edge[] = layout.links.map((e: any, i: number) => {
    const color =
      impact[e.src]?.path[1] === e.dst
        ? health[impact[e.src].level]
        : [e.src, e.dst].includes(selected)
          ? "#58d9fb"
          : "#50688a";
    return {
      id: String(i),
      source: e.src,
      target: e.dst,
      animated:
        !!impact[e.dst] && !!impact[e.src] && impact[e.src].path[1] === e.dst,
      style: {
        stroke: color,
        strokeWidth: 2,
        strokeDasharray: e.required ? undefined : "5 5",
      },
      markerEnd: { type: MarkerType.ArrowClosed, color },
    };
  });
  return (
    <ReactFlow
      nodes={nodes}
      edges={edges}
      nodesDraggable={false}
      onNodeClick={(_, n) => pick(n.id)}
      fitView
      fitViewOptions={{ padding: { x: "32px", y: "60px" } }}
      minZoom={0.08}
      maxZoom={2.3}
      className="dark"
    >
      <Controls showInteractive={false} />
      <Background color="#3a506c" gap={19} size={1.1} />
      <MiniMap
        pannable
        zoomable
        nodeColor={(n) => colors[graph.nodes[n.id].kind]}
        maskColor="#0c162780"
        style={{ width: 130, height: 80 }}
      />
    </ReactFlow>
  );
}
