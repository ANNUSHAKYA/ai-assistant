# ACME CORP - SECURITY COMPLIANCE GUIDELINES

## Information Security Framework
Acme Corp aligns its security operations with the SOC 2 Type II and ISO 27001 standards. This guide details the mandatory controls required to maintain compliance across all departments.

### Access Control & Password Management
All employees and contractors must protect company credentials and abide by the following password policy:
- **Length**: Passwords must be at least 12 characters long.
- **Complexity**: Passwords must include a mix of uppercase letters, lowercase letters, numbers, and special characters.
- **Multi-Factor Authentication (MFA)**: MFA must be enabled on all systems and tools, including email, AWS, and Git repositories. No exceptions are allowed.
- **Rotation**: Passwords do not require rotation unless a compromise is suspected, but session tokens must expire after 8 hours of inactivity.

### Data Retention Policy
Customer and company data must be handled according to strict retention rules to maintain compliance:
- **Financial Records**: Must be kept for a minimum of 7 years in an archived, read-only state.
- **System Logs**: Audit trails and access logs must be retained for 1 year in CloudWatch or BigQuery.
- **Customer Account Information**: Retention continues for the duration of the customer contract and is deleted within 90 days of contract termination.
- **Compliance Training Certificates**: Training records must be retained for 3 years.

### Physical Security Controls
Acme Corp office facilities utilize electronic badge access. Badge sharing or tailgating is strictly prohibited. All visitors must be registered at the reception desk, wear a temporary visitor badge at all times, and remain accompanied by an escort.
Compliance audits are performed bi-annually by the Security Committee.
