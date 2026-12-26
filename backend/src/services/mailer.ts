export interface EmailSender {
  sendPasswordResetEmail(params: {
    to: string;
    resetUrl: string;
  }): Promise<void>;
}

export class LoggingEmailSender implements EmailSender {
  async sendPasswordResetEmail(params: {
    to: string;
    resetUrl: string;
  }): Promise<void> {
    // Never log the raw token in production logs
    const safeHost = new URL(params.resetUrl).origin;
    console.info(
      `[EmailSender] Dispatched password reset email to ${params.to} (origin=${safeHost})`
    );
  }
}
