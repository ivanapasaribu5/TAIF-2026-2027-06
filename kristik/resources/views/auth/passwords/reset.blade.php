@extends('master')

@section('title')
  <title>DiTenun WebApp - Forgot Password</title>
@endsection

@section('style')
  <style>
    @media (min-width: 767px) {
      .navbar {
        padding: .5rem 5rem
      }
    }
    @media (max-width: 375px) {
      .login-btn {
        display: none !important
      }
    }
    .nav-item, .nav-item:last-child {
      font-size: 18px;
      background: none;
    }
    @media (max-width: 768px) {
      .nav.custom-menu {
        display: none;
      }
    }
  </style>
@endsection

@section('content')
@include('auth.nav_bar')
<div class="middle-box text-center animated fadeInDown pb-5">
  <div class="p-5 bg-light rounded">
    <h3>Atur Kata Sandi Baru</h3>
    <p>Masukkan password baru untuk akun ini.</p>
    @if (session('status'))
    <div class="alert alert-success" role="alert">
      {{ session('status') }}
    </div>
    @endif
    <form class="m-t" role="form" method="POST" action="{{ route('password.update') }}">
      @csrf
      <input type="hidden" name="token" value="{{ $token }}">
      <div class="form-group">
        <input id="email" type="email" class="form-control @error('email') is-invalid @enderror" name="email" value="{{ $email ?? old('email') }}" autocomplete="email" autofocus placeholder="Email" readonly>
        @error('email')
          <span class="invalid-feedback" role="alert">
            <strong>{{ $message }}</strong>
          </span>
        @enderror
      </div>
      <div class="form-group">
        <input id="password" type="password" class="form-control @error('password') is-invalid @enderror" name="password" required autocomplete="new-password" placeholder="Kata Sandi">
        @error('password')
          <span class="invalid-feedback" role="alert">
            <strong>{{ $message }}</strong>
          </span>
        @enderror
      </div>
      <div class="form-group">
        <input id="password-confirm" type="password" class="form-control" name="password_confirmation" required autocomplete="new-password" placeholder="Ulangi Kata Sandi">
      </div>
      <div style="margin-bottom: 20px">
        <button type="submit" class="btn btn-primary full-width block m-b" style="margin: auto">Selesai</button>
      </div>
    </form>
    <p class="m-t"> <small>DiTenun WebApp &copy; 2020</small> </p>
  </div>
</div>
@endsection

@section('script')
  <script>
    $(document).ready(function() {
      $('body').addClass('auth-bg');
    });
  </script>
@endsection
