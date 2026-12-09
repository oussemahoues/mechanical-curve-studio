# Repository publication checklist

This source candidate has not been uploaded to GitHub. Suggested repository name: `mechanical-curve-studio`.

1. Confirm ownership and permission to redistribute the code, the supplied HTML calculator and its embedded material-reference data. Review the standards-derived tables and third-party links in the calculator; this package does not grant rights to redistribute copyrighted standards content.
2. Choose a license. MIT is a straightforward permissive option if the owner wants to permit commercial use and modification, but no license has been assigned automatically. Consult the relevant rights holder if the work was created under employment or customer obligations.
3. Create a private repository first and commit the contents of this folder. Keep laboratory scans, real job files and private artifacts outside the repository.
4. Run the Source regression workflow and manually trigger the Windows build workflow. Download the built artifact and verify it on a clean Windows x64 machine without Python.
5. Publish a release only after reviewing the output, licensing, source provenance and target-machine results. If publishing publicly, confirm the repository visibility explicitly.

The repository has source-only CI and a manually triggered Windows build. Neither workflow automatically creates a public release. GitHub-hosted build and native Windows validation remain pending.
