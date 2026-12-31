Quick Start
===========

Complete :doc:`installation` before compiling your manuscript.

Create a Project
----------------

Create the project from the template:

.. code-block:: bash

    scitex-writer create-project ./my-manuscript

If Git reports ``Author identity unknown``, set your identity with
``git config --global user.name "Your Name"`` and
``git config --global user.email "you@example.com"`` before creating the project.

Or using Python:

.. code-block:: python

    import scitex_writer as sw
    sw.ensure_workspace("./my-manuscript")

Project Structure
-----------------

The workspace of the project has this structure:

.. code-block:: text

    my-manuscript/.scitex/writer/
    ├── 00_shared/           # Title, authors, keywords and bibliography
    │   └── bib_files/       # BibTeX files
    ├── 01_manuscript/       # Main manuscript
    │   └── contents/        # Text, figures, tables
    ├── 02_supplementary/    # Supplementary materials
    └── 03_revision/         # Revision with tracked changes

Compile Documents
-----------------

Compile your manuscript to PDF:

.. code-block:: bash

    scitex-writer compile-manuscript -p ./my-manuscript

The other document types:

.. code-block:: bash

    scitex-writer compile-supplementary -p ./my-manuscript
    scitex-writer compile-revision -p ./my-manuscript

Using Python:

.. code-block:: python

    import scitex_writer as sw

    # Compile manuscript
    result = sw.compile.manuscript("./my-manuscript")
    print(f"PDF: {result['output_pdf']}")

Manage Bibliography
-------------------

List or add bibliography entries (these take the workspace, not the project root):

.. code-block:: bash

    # List entries
    scitex-writer bib list-entries -p ./my-manuscript/.scitex/writer

    # Add entry
    scitex-writer bib add entry.bib -p ./my-manuscript/.scitex/writer

Using Python:

.. code-block:: python

    import scitex_writer as sw

    workspace = "./my-manuscript/.scitex/writer"
    entries = sw.bib.list_entries(workspace)
    sw.bib.add(workspace, "@article{...}")

MCP Server for AI Agents
------------------------

Start the MCP server for AI agent integration:

.. code-block:: bash

    scitex-writer mcp start

This exposes the ``writer_*`` tools via the Model Context Protocol;
``scitex-writer mcp list-tools`` prints them.
