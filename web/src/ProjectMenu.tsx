import { Ellipsis, FolderPlus, Settings2, SquarePen, Trash2 } from "lucide-react";
import { api, type Project } from "./api";
import { t } from "./i18n";
import { go } from "./router";
import { useShared } from "./shared";
import { Menu, MenuItem, MenuLine } from "./ui";

interface Props {
  project: Project;
  onEdit: (project: Project) => void;
}

export function ProjectMenu({ project, onEdit }: Props) {
  const { confirm, report, addFolder, state } = useShared();
  const remove = async () => {
    const yes = await confirm({
      title: t("Remove {name} from the list?", { name: project.name }),
      text: t("Its data, its figures and its conversations stay on the disk, in {path}. Add this folder again to find them.", {
        path: project.root.replace(state.home, "~"),
      }),
      action: t("Remove"),
      danger: true,
    });
    if (yes) await api.removeProject(project.id).catch(report);
  };
  return (
    <Menu
      align="start"
      trigger={
        <button type="button" className="icon-button" aria-label={t("Actions on {name}", { name: project.name })}>
          <Ellipsis size={16} aria-hidden="true" />
        </button>
      }
    >
      {project.available && (
        <>
          <MenuItem icon={SquarePen} onSelect={() => go(project.id)}>
            {t("New conversation")}
          </MenuItem>
          <MenuItem icon={FolderPlus} onSelect={() => addFolder(project)}>
            {t("Add a folder")}
          </MenuItem>
          <MenuItem icon={Settings2} onSelect={() => onEdit(project)}>
            {t("Project settings")}
          </MenuItem>
          <MenuLine />
        </>
      )}
      <MenuItem icon={Trash2} danger onSelect={() => void remove()}>
        {t("Remove from the list")}
      </MenuItem>
    </Menu>
  );
}
