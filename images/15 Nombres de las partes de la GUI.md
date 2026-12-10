
Los nombres de las partes marcadas en la imagen, basados en la arquitectura del proyecto (`lfmapp/ui/`):

![](15-linux-file-manager-Breeze-icon-theme_and_Breeze-Style_on_View-Details-View_Fix-6_with-explanations.png)

1. **Barra lateral (Sidebar)** con funcionabilidad **sidebar resizable** (barra lateral redimensionable).— Panel izquierdo con "Acceso rápido, Este equipo, Red, Marcadores y Recientes". Código: `lfmapp/ui/sidebar.py` (clase `Sidebar`). En la imagen el **número 1** de la flecha está ubicado en el elemento específico que se puede arrastrar al darle clic y sostener el clic y moverse a la derecha o izquierda que hará que  el panel de la izquierda se haga más angosto o más ancho. La raya divisoria entre la barra lateral y el área principal se llama **splitter handle** o **resize handle** (mango/divisor), en español se le suele decir **barra divisoria**, **control deslizante del divisor** o simplemente **mango de redimensionamiento**. En el `ROADMAP.md` (fase 14.3) aparece descrito como: "Make the sidebar resizable (min ~48 px icon rail, default ~170 px, max ~320 px), collapsible by dragging or with a toolbar/View toggle and `F9`; remember width and state." En el código, está bajo `QSplitter` y `setSizes([170, 760, 220])`, y la característica de usuario es "sidebar resizable" o "redimensionar la barra lateral".
2. **Fila de archivo / elemento de lista (File row / List item)** — Una fila en la vista Detalles del área principal (workspace), con icono, nombre, tamaño y tipo. Código: `lfmapp/models/file_system_model.py` + vistas del workspace.
3. **Encabezado de columna (Column header)** — Cabecera de columna en la vista Detalles (ej. "Tamaño", "Nombre", "Tipo"). Ordena al hacer clic.
4. **Panel de vista previa (Preview panel)** — Panel derecho que muestra "Select a file to preview." cuando no hay selección.
5. **Barra de menú (Menu bar)** — Barra superior con File, Edit, View, Share, Go, Tools, Help.
6. **Barra de direcciones / Barra de migas de pan (Address bar / Breadcrumb path bar)** — Muestra la ruta actual ("Descargas"), editable con `Ctrl+L` / `F6`. Código: `lfmapp/ui/breadcrumb.py` (clase `BreadcrumbPathBar`).


