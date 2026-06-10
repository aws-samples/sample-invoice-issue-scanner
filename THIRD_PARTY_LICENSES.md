<!-- Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved. -->
<!-- SPDX-License-Identifier: MIT-0 -->

# Third-Party Licenses

This project includes third-party software packages as runtime dependencies in
the AWS Lambda deployment layer. These packages are installed from PyPI at
deploy time and are not modified.

## Lambda Layer Dependencies

| Package | Version | License | Source |
|---------|---------|---------|--------|
| FastAPI | 0.115.x | MIT | https://github.com/fastapi/fastapi |
| Starlette | 0.45.x | BSD-3-Clause | https://github.com/encode/starlette |
| Pydantic | 2.11.x | MIT | https://github.com/pydantic/pydantic |
| Mangum | 0.19.x | MIT | https://github.com/jordanerber/mangum |
| psycopg2-binary | 2.9.x | LGPL-3.0 | https://github.com/psycopg/psycopg2 |
| AnyIO | 4.x | MIT | https://github.com/agronholm/anyio |
| typing_extensions | 4.x | PSF-2.0 | https://github.com/python/typing_extensions |
| sniffio | 1.x | MIT/Apache-2.0 | https://github.com/python-trio/sniffio |
| idna | 3.x | BSD-3-Clause | https://github.com/kjd/idna |
| annotated-types | 0.7.x | MIT | https://github.com/annotated-types/annotated-types |

## Frontend Dependencies (npm)

Frontend JavaScript dependencies are managed via `package.json` and installed
from the npm registry at build time. Each package retains its own license file
within `node_modules/`. Key dependencies:

| Package | License |
|---------|---------|
| React | MIT |
| React DOM | MIT |
| React Router | MIT |
| Vite | MIT |
| Tailwind CSS | MIT |
| TanStack Query | MIT |
| Axios | MIT |
| Recharts | MIT |
| Lucide React | ISC |

## License Texts

Full license texts for each package are available in the respective package
repositories linked above, and within `node_modules/<package>/LICENSE` after
running `npm install`.

### LGPL-3.0 Notice (psycopg2-binary)

This project uses `psycopg2-binary` as a pre-compiled binary distribution.
The source code for psycopg2 is available at https://github.com/psycopg/psycopg2
under the GNU Lesser General Public License v3.0. This project does not modify
psycopg2 source code. The binary is dynamically linked and used as-is from PyPI.
