import { useState } from "react";
import { shellPerson } from "@/gallery/fixtures/shell";
import {
  clampWidth,
  currentView,
  widthLimit,
  withView,
  type SideSlot,
  type SlotName,
  type SlotView,
} from "@/shell/layout";
import { selectClass, Slots } from "@/shell/Slots";
import { teamViewIds, ViewHost } from "@/shell/ViewHost";
import { slotTeams, type SlotFixture } from "./fixtures/slots";

const noop = () => undefined;

/**
 * One arrangement of the slots in a box of its own, as wide as the window it stands for.
 * It works (the dividers drag, the pickers change) but remembers nothing: it is a picture
 * of the shell, not the shell. A box wider than the preview scrolls inside itself.
 */
export function SlotStage({ fixture }: { fixture: SlotFixture }) {
  const [layout, setLayout] = useState(fixture.layout);
  const [widths, setWidths] = useState(fixture.widths);
  const maxWidths = {
    left: widthLimit("left", fixture.width, fixture.visible.docked, widths),
    right: widthLimit("right", fixture.width, fixture.visible.docked, widths),
  };
  const first = slotTeams[0];
  const [team, setTeam] = useState(fixture.team ?? first);

  function renderView(slot: SlotName, view: SlotView) {
    const shown = view === currentView ? fixture.address : view;
    return (
      <ViewHost
        view={shown}
        slot={slot}
        team={team}
        openTeam={fixture.team}
        teams={{ status: "ready", teams: [...slotTeams] }}
        person={shellPerson}
        reloadTeams={noop}
      />
    );
  }

  function renderTools(slot: SideSlot) {
    if (fixture.team !== undefined || !teamViewIds.includes(layout[slot])) {
      return null;
    }
    return (
      <select
        aria-label="Team"
        value={team?.name}
        onChange={(event) => {
          setTeam(slotTeams.find((found) => found.name === event.target.value));
        }}
        className={selectClass}
      >
        {slotTeams.map((found) => (
          <option key={found.id} value={found.name}>
            {found.name}
          </option>
        ))}
      </select>
    );
  }

  return (
    <div
      role="region"
      aria-label={fixture.name}
      tabIndex={0}
      className="overflow-x-auto rounded-lg"
    >
      <div
        style={{ width: fixture.width }}
        className="relative flex h-128 flex-col bg-background"
      >
        <Slots
          contained
          layout={layout}
          visible={fixture.visible}
          widths={widths}
          maxWidths={maxWidths}
          onWidth={(side, width) => {
            setWidths((current) => ({
              ...current,
              [side]: clampWidth(side, Math.min(width, maxWidths[side])),
            }));
          }}
          onView={(slot, view) => {
            setLayout((current) => withView(current, slot, view));
          }}
          onCloseOverlay={noop}
          renderView={renderView}
          renderTools={renderTools}
        />
      </div>
    </div>
  );
}
