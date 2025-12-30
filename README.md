# Personal Finance Ingest

Serverless pipeline that ingests bank statement emails, extracts attachments, and normalizes transactions on AWS.

## Project structure

- `lambda/unpack_email/` - Lambda that unpacks email attachments from S3.
- `lambda/process_excel/` - Lambda that converts Excel files to CSV.
- `lambda/process_bank/` - Lambda that standardizes bank CSV formats.
- `lambda/process_transaction/` - Lambda that formats transactions for Google Sheets.
- `lambda/utils_layer/` - Shared utilities packaged as a Lambda layer.
- `template.yaml` - AWS SAM template defining the resources.

## Deploy the application

The Serverless Application Model Command Line Interface (SAM CLI) builds and deploys the application. It uses Docker to run your functions in an Amazon Linux environment matching Lambda.

Prerequisites:

- SAM CLI - https://docs.aws.amazon.com/serverless-application-model/latest/developerguide/serverless-sam-cli-install.html
- Python 3 - https://www.python.org/downloads/
- Docker - https://hub.docker.com/search/?type=edition&offering=community

Build and deploy:

```bash
sam build
sam deploy
```

During `sam deploy`, you will be prompted for:

- Stack name (unique in your account/region)
- AWS Region
- Confirm changes before deploy
- Allow SAM CLI IAM role creation
- Save arguments to `samconfig.toml`

## Logs

```bash
sam logs -n EmailAttachmentExtractorFunction --stack-name "<stack-name>" --tail
```

## Cleanup

```bash
sam delete --stack-name "<stack-name>"
```

## Resources

- https://docs.aws.amazon.com/serverless-application-model/latest/developerguide/what-is-sam.html
- https://aws.amazon.com/serverless/serverlessrepo/
