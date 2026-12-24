.. SciTeX Writer documentation master file

SciTeX Writer - LaTeX Manuscript Compilation
=============================================

**SciTeX Writer** is a LaTeX manuscript compilation system designed for scientific documents. It provides four interfaces: Python API, CLI, GUI editor, and MCP server for AI agents.

.. toctree::
   :maxdepth: 2
   :caption: Getting Started

   installation
   quickstart

.. toctree::
   :maxdepth: 2
   :caption: API Reference

   api/scitex_writer

Key Features
------------

- **Five Interfaces**: Shell/Make, Python API, CLI, GUI editor, and MCP server
- **GUI Editor**: Browser-based LaTeX editor with PDF preview (``scitex-writer gui open``)
- **Container-based Compilation**: Consistent LaTeX compilation across environments
- **Document Types**: Manuscript, Supplementary, and Revision documents
- **Bibliography Management**: BibTeX handling with list, add, remove, merge operations
- **Figure/Table Management**: Automatic format conversion and organization
- **AI Integration**: MCP server for AI agent workflows

Quick Example
-------------

Python API:

.. code-block:: python

    import scitex_writer as sw

    # Create a project; its workspace is my-paper/.scitex/writer
    sw.ensure_workspace("my-paper")

    # Compile manuscript
    result = sw.compile.manuscript("my-paper")

    # List bibliography entries
    entries = sw.bib.list_entries("my-paper/.scitex/writer")

CLI:

.. code-block:: bash

    # Create a project
    scitex-writer create-project my-paper

    # Compile manuscript
    scitex-writer compile-manuscript -p my-paper

    # List bibliography entries
    scitex-writer bib list-entries -p my-paper/.scitex/writer

MCP Server:

.. code-block:: bash

    # Start MCP server
    scitex-writer mcp start

Indices and tables
==================

* :ref:`genindex`
* :ref:`modindex`
* :ref:`search`
