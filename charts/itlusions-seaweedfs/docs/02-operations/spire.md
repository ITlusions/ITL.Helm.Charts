# S3 access with SPIFFE workload identity

A pod trades its SPIRE JWT-SVID for temporary S3 keys; no key or secret is stored in the application.

1. Copy `examples/spire/iam.sample.json` outside git, set `sts.signingKey`, and create the Secret
   `seaweedfs-s3-iam` (key `iam.json`). Add `-f values-sts.yaml` to the install.
2. Give each application its own role and policy. The trust policy must pin `oidc:sub` to the full SPIFFE ID,
   otherwise every workload in the cluster can take the role.
3. Test with `examples/spire/test-pods.yaml` (needs SPIRE with the CSI driver and the bucket `loki`): the `loki`
   pod can use only bucket `loki`; the `intruder` pod is refused.

The iam file is read at startup: restart the S3 deployment after changing it.
